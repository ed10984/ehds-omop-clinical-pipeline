"""Tests for GDPR/RGPD pseudonymization and Bronze-layer Parquet ingestion."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pytest

from src.ingestion.generate_sample_synthea import generate_synthea_dataset
from src.ingestion.ingest_synthea import SYNTHEA_TABLES, ingest_synthea_to_bronze
from src.ingestion.pseudonymize import (
    DEFAULT_DEV_SALT,
    PII_COLUMNS,
    SALT_ENV_VAR,
    find_pii_columns,
    get_pseudonym_salt,
    pseudonymize_dataframe,
    pseudonymize_id,
    strip_pii,
)

SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


class TestPseudonymizeId:
    def test_hashing_is_deterministic_and_sha256_hex(self) -> None:
        raw_id = "29a3b2e9-5d65-4441-9588-42dea2bc372f"
        h1 = pseudonymize_id(raw_id, salt="unit-test-salt")
        h2 = pseudonymize_id(raw_id, salt="unit-test-salt")

        assert h1 == h2
        assert SHA256_HEX_RE.match(h1)
        assert h1 != raw_id

    def test_different_inputs_produce_different_hashes(self) -> None:
        h1 = pseudonymize_id("patient-001", salt="unit-test-salt")
        h2 = pseudonymize_id("patient-002", salt="unit-test-salt")
        assert h1 != h2

    def test_different_salts_produce_different_hashes(self) -> None:
        raw_id = "patient-001"
        assert pseudonymize_id(raw_id, salt="salt-a") != pseudonymize_id(raw_id, salt="salt-b")

    def test_env_var_salt_and_dev_fallback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv(SALT_ENV_VAR, raising=False)
        assert get_pseudonym_salt() == DEFAULT_DEV_SALT

        monkeypatch.setenv(SALT_ENV_VAR, "prod-secret-salt-2026")
        assert get_pseudonym_salt() == "prod-secret-salt-2026"
        assert pseudonymize_id("p-1") == pseudonymize_id("p-1", salt="prod-secret-salt-2026")

    @pytest.mark.parametrize("bad_id", [None, "", "   ", float("nan")])
    def test_rejects_null_or_blank_patient_id(self, bad_id: object) -> None:
        with pytest.raises(ValueError):
            pseudonymize_id(bad_id, salt="unit-test-salt")  # type: ignore[arg-type]


class TestPiiStripping:
    def test_strips_synthea_and_br_pii_columns_case_insensitively(self) -> None:
        df = pd.DataFrame(
            {
                "Id": ["p-1"],
                "BIRTHDATE": ["1980-05-12"],
                "GENDER": ["F"],
                "FIRST": ["Maria"],
                "MIDDLE": ["Clara"],
                "LAST": ["Silva"],
                "MAIDEN": ["Santos"],
                "PREFIX": ["Mrs."],
                "SUFFIX": [""],
                "SSN": ["123-45-6789"],
                "CPF": ["123.456.789-00"],
                "DRIVERS": ["S12345678"],
                "PASSPORT": ["X12345678X"],
                "ADDRESS": ["100 Beacon St"],
                "BIRTHPLACE": ["Boston MA US"],
                "ZIP": ["02115"],
                "LAT": ["42.3467"],
                "LON": ["-71.0972"],
                "email": ["maria@example.org"],
                "STATE": ["Massachusetts"],
            }
        )

        result = pseudonymize_dataframe(df, patient_id_column="Id", salt="test-salt")

        assert find_pii_columns(result.columns) == []
        assert set(result.columns) == {"Id", "BIRTHDATE", "GENDER", "STATE"}
        assert result.loc[0, "Id"] == pseudonymize_id("p-1", salt="test-salt")
        # Original DataFrame must remain untouched
        assert "SSN" in df.columns
        assert df.loc[0, "Id"] == "p-1"

    def test_strip_pii_supports_extra_columns(self) -> None:
        df = pd.DataFrame({"Id": ["p-1"], "CUSTOM_SECRET": ["abc"], "GENDER": ["M"]})
        cleaned = strip_pii(df, extra_pii_columns=["custom_secret"])
        assert list(cleaned.columns) == ["Id", "GENDER"]


class TestBronzeIngestion:
    def test_end_to_end_bronze_ingestion_no_pii_leak_and_idempotent(
        self, tmp_path: Path
    ) -> None:
        raw_dir = tmp_path / "raw"
        bronze_dir = tmp_path / "bronze"
        salt = "pipeline-test-salt"

        generate_synthea_dataset(output_dir=raw_dir, n_patients=15, seed=99)

        counts_run_1 = ingest_synthea_to_bronze(raw_dir=raw_dir, bronze_dir=bronze_dir, salt=salt)
        patients_run_1 = pd.read_parquet(bronze_dir / "patients.parquet")

        # Re-run to verify strict idempotency
        counts_run_2 = ingest_synthea_to_bronze(raw_dir=raw_dir, bronze_dir=bronze_dir, salt=salt)
        patients_run_2 = pd.read_parquet(bronze_dir / "patients.parquet")

        assert counts_run_1 == counts_run_2
        pd.testing.assert_frame_equal(patients_run_1, patients_run_2)

        raw_patients = pd.read_csv(raw_dir / "patients.csv", dtype=str)
        expected_hashes = {
            pseudonymize_id(raw_id, salt=salt) for raw_id in raw_patients["Id"].tolist()
        }
        raw_uuids = set(raw_patients["Id"].tolist())
        raw_ssns = set(raw_patients["SSN"].dropna().tolist())
        raw_addresses = set(raw_patients["ADDRESS"].dropna().tolist())

        # Verify every Bronze Parquet table has no PII columns and consistent patient hashes
        for spec in SYNTHEA_TABLES:
            parquet_path = bronze_dir / f"{spec.name}.parquet"
            assert parquet_path.exists()
            df = pd.read_parquet(parquet_path)

            lower_cols = {col.lower() for col in df.columns}
            leaked_pii_cols = lower_cols.intersection(PII_COLUMNS)
            assert leaked_pii_cols == set(), f"PII columns leaked in {spec.name}: {leaked_pii_cols}"

            id_series = df[spec.patient_id_column]
            assert id_series.map(lambda v: bool(SHA256_HEX_RE.match(str(v)))).all()
            assert set(id_series.unique()).issubset(expected_hashes)
            assert set(id_series.unique()).isdisjoint(raw_uuids)

            # Ensure raw SSNs and street addresses do not appear anywhere in Bronze values
            serialized = df.astype(str).to_string()
            for ssn in raw_ssns:
                assert ssn not in serialized
            for address in raw_addresses:
                assert address not in serialized

        assert set(patients_run_1["Id"].unique()) == expected_hashes

    def test_workspace_bronze_layer_has_no_pii_and_matches_raw_counts(self) -> None:
        raw_dir = Path("data/raw")
        bronze_dir = Path("data/bronze")
        if not (bronze_dir / "patients.parquet").exists():
            pytest.skip("Workspace data/bronze/ not yet materialized")

        bronze_patients = pd.read_parquet(bronze_dir / "patients.parquet")
        patient_hashes = set(bronze_patients["Id"].unique())

        for spec in SYNTHEA_TABLES:
            raw_df = pd.read_csv(raw_dir / spec.csv_filename, dtype=str)
            bronze_df = pd.read_parquet(bronze_dir / f"{spec.name}.parquet")

            assert len(bronze_df) == len(raw_df)
            assert find_pii_columns(bronze_df.columns) == []
            assert set(bronze_df[spec.patient_id_column].unique()).issubset(patient_hashes)
            assert bronze_df[spec.patient_id_column].map(
                lambda v: bool(SHA256_HEX_RE.match(str(v)))
            ).all()
