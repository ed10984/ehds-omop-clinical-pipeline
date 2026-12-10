"""Idempotent Bronze-layer ingestion from raw Synthea CSVs to Parquet.

Reads Synthea CSV exports from ``data/raw/``, applies GDPR/RGPD PII stripping
and deterministic salted SHA-256 patient pseudonymization, and writes columnar
Parquet files atomically into ``data/bronze/``.
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.ingestion.pseudonymize import get_pseudonym_salt, pseudonymize_dataframe

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SyntheaTableSpec:
    name: str
    csv_filename: str
    patient_id_column: str


SYNTHEA_TABLES: tuple[SyntheaTableSpec, ...] = (
    SyntheaTableSpec(name="patients", csv_filename="patients.csv", patient_id_column="Id"),
    SyntheaTableSpec(name="encounters", csv_filename="encounters.csv", patient_id_column="PATIENT"),
    SyntheaTableSpec(name="conditions", csv_filename="conditions.csv", patient_id_column="PATIENT"),
    SyntheaTableSpec(
        name="medications", csv_filename="medications.csv", patient_id_column="PATIENT"
    ),
    SyntheaTableSpec(
        name="observations", csv_filename="observations.csv", patient_id_column="PATIENT"
    ),
)


def _write_parquet_atomic(df: pd.DataFrame, target_path: Path) -> None:
    """Write Parquet atomically via temporary file + replace for idempotency."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".parquet.tmp")
    try:
        df.to_parquet(tmp_path, engine="pyarrow", compression="snappy", index=False)
        tmp_path.replace(target_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def ingest_table(
    spec: SyntheaTableSpec,
    raw_dir: Path,
    bronze_dir: Path,
    salt: str,
) -> int:
    """Ingest a single Synthea CSV table into a pseudonymized Bronze Parquet file."""
    csv_path = raw_dir / spec.csv_filename
    if not csv_path.exists():
        raise FileNotFoundError(f"Expected raw Synthea file not found: {csv_path}")

    # Read all columns as string in Bronze to prevent code/FIPS/numeric-string corruption
    raw_df = pd.read_csv(csv_path, dtype=str, keep_default_na=True)
    bronze_df = pseudonymize_dataframe(
        raw_df,
        patient_id_column=spec.patient_id_column,
        salt=salt,
    )

    target_path = bronze_dir / f"{spec.name}.parquet"
    _write_parquet_atomic(bronze_df, target_path)
    return len(bronze_df)


def ingest_synthea_to_bronze(
    raw_dir: Path = Path("data/raw"),
    bronze_dir: Path = Path("data/bronze"),
    salt: str | None = None,
) -> dict[str, int]:
    """Ingest all Synthea CSV files from ``raw_dir`` into ``bronze_dir`` as Parquet."""
    effective_salt = get_pseudonym_salt(salt)
    bronze_dir.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}
    for spec in SYNTHEA_TABLES:
        row_count = ingest_table(
            spec=spec, raw_dir=raw_dir, bronze_dir=bronze_dir, salt=effective_salt
        )
        counts[spec.name] = row_count
        logger.info(
            "Ingested %s -> %s (%d rows)",
            spec.csv_filename,
            f"{spec.name}.parquet",
            row_count,
        )

    return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    parser = argparse.ArgumentParser(
        description="Ingest raw Synthea CSVs into pseudonymized Bronze Parquet files."
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=Path("data/raw"),
        help="Directory containing raw Synthea CSV files (default: data/raw).",
    )
    parser.add_argument(
        "--bronze-dir",
        type=Path,
        default=Path("data/bronze"),
        help="Target directory for Bronze Parquet files (default: data/bronze).",
    )
    args = parser.parse_args()

    counts = ingest_synthea_to_bronze(raw_dir=args.raw_dir, bronze_dir=args.bronze_dir)
    print(f"Bronze ingestion complete ({args.bronze_dir.resolve()}):")
    for table_name, row_count in counts.items():
        print(f"  - {table_name}.parquet: {row_count:,} rows")


if __name__ == "__main__":
    main()
