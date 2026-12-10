"""GDPR/RGPD & EHDS pseudonymization utilities for clinical data ingestion.

Provides deterministic salted SHA-256 hashing for patient identifiers and
case-insensitive stripping of direct and fine-grained geographic PII columns
before data lands in the Bronze layer.
"""

from __future__ import annotations

import hashlib
import logging
import os
from collections.abc import Iterable

import pandas as pd

logger = logging.getLogger(__name__)

SALT_ENV_VAR = "EHDS_PSEUDONYM_SALT"
DEFAULT_DEV_SALT = "ehds-omop-dev-salt-do-not-use-in-production"

# Direct identifiers and fine-grained geographic PII (lowercase canonical names)
PII_COLUMNS: frozenset[str] = frozenset(
    {
        # Government & national IDs
        "ssn",
        "cpf",
        "rg",
        "cns",
        "drivers",
        "passport",
        # Personal names
        "prefix",
        "first",
        "middle",
        "last",
        "suffix",
        "maiden",
        "name",
        "full_name",
        "nome",
        # Fine-grained location & contact info
        "birthplace",
        "address",
        "street",
        "endereco",
        "zip",
        "zipcode",
        "postal_code",
        "cep",
        "lat",
        "lon",
        "latitude",
        "longitude",
        "email",
        "phone",
        "telephone",
    }
)


def get_pseudonym_salt(salt: str | None = None) -> str:
    """Resolve the pseudonymization salt.

    Priority:
    1. Explicit ``salt`` argument (if provided).
    2. Environment variable ``EHDS_PSEUDONYM_SALT``.
    3. Development fallback ``DEFAULT_DEV_SALT`` (with a warning).
    """
    if salt is not None:
        if not salt.strip():
            raise ValueError("Pseudonymization salt must not be empty.")
        return salt

    env_salt = os.getenv(SALT_ENV_VAR)
    if env_salt:
        return env_salt

    logger.warning(
        "Environment variable %s is not set; using default development salt. "
        "Set %s in production environments.",
        SALT_ENV_VAR,
        SALT_ENV_VAR,
    )
    return DEFAULT_DEV_SALT


def pseudonymize_id(raw_id: str, salt: str | None = None) -> str:
    """Return a deterministic salted SHA-256 hex digest (64 chars) for a patient ID."""
    if raw_id is None or pd.isna(raw_id):
        raise ValueError("Patient ID cannot be null or NaN.")

    normalized_id = str(raw_id).strip()
    if not normalized_id:
        raise ValueError("Patient ID cannot be empty or whitespace.")

    effective_salt = get_pseudonym_salt(salt)
    payload = f"{effective_salt}:{normalized_id}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def find_pii_columns(
    columns: Iterable[str],
    extra_pii_columns: Iterable[str] | None = None,
) -> list[str]:
    """Identify columns matching the configured PII denylist (case-insensitive)."""
    denylist = set(PII_COLUMNS)
    if extra_pii_columns:
        denylist.update(col.strip().lower() for col in extra_pii_columns)

    return [col for col in columns if col.strip().lower() in denylist]


def strip_pii(
    df: pd.DataFrame,
    extra_pii_columns: Iterable[str] | None = None,
) -> pd.DataFrame:
    """Return a copy of ``df`` with all detected PII columns removed."""
    cols_to_drop = find_pii_columns(df.columns, extra_pii_columns=extra_pii_columns)
    return df.drop(columns=cols_to_drop).copy()


def pseudonymize_dataframe(
    df: pd.DataFrame,
    patient_id_column: str,
    salt: str | None = None,
    extra_pii_columns: Iterable[str] | None = None,
) -> pd.DataFrame:
    """Remove PII columns and replace ``patient_id_column`` with salted SHA-256 hashes."""
    if patient_id_column not in df.columns:
        raise KeyError(
            f"Patient ID column '{patient_id_column}' not found in columns: {list(df.columns)}"
        )

    cleaned = strip_pii(df, extra_pii_columns=extra_pii_columns)

    if cleaned[patient_id_column].isna().any():
        raise ValueError(f"Column '{patient_id_column}' contains null values.")

    effective_salt = get_pseudonym_salt(salt)
    cleaned[patient_id_column] = cleaned[patient_id_column].map(
        lambda value: pseudonymize_id(value, salt=effective_salt)
    )
    return cleaned
