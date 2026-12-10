# EHDS OMOP Clinical Data Pipeline

[![Clinical Pipeline CI](https://github.com/ed10984/ehds-omop-clinical-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/ed10984/ehds-omop-clinical-pipeline/actions/workflows/ci.yml)

> **Resumen Ejecutivo (Español)**
>
> Este proyecto implementa un pipeline de ingeniería de datos clínicos de extremo a extremo diseñado bajo los principios del **Espacio Europeo de Datos Sanitarios (EHDS)** y el cumplimiento del **RGPD (GDPR)** para el uso secundario de datos de salud. A partir de registros clínicos sintéticos con esquema oficial **Synthea** (SNOMED-CT, RxNorm y LOINC), la arquitectura Medallion aplica **pseudonimización determinista (SHA-256 con salt)** y eliminación estricta de PII en la capa **Bronze (Parquet)**, estandariza los datos al modelo común **OMOP CDM v5.4** mediante **dbt Core + DuckDB** en la capa **Silver** con auditoría de calidad clínica estilo **OHDSI DQD** (aislando anomalías en tablas de **cuarentena** sin pérdida silenciosa de datos), expone cohortes analíticas de **Real-World Evidence (RWE)** en la capa **Gold** (cohorte de Diabetes Mellitus Tipo 2 con último valor de HbA1c y conteo de medicación activa) y ofrece un **dashboard interactivo en Streamlit** conectado directamente a DuckDB. Todo el ciclo está automatizado con `Makefile`, `pytest`, `ruff` y **GitHub Actions CI**.

---

## Overview

**`ehds-omop-clinical-pipeline`** is a production-styled healthcare data engineering pipeline built with **Python**, **DuckDB**, **Apache Parquet**, **dbt Core (`dbt-duckdb`)**, **Streamlit**, and **pytest**.

It demonstrates how raw Electronic Health Record (EHR) exports can be transformed safely, reproducibly, and transparently into **OMOP CDM v5.4** and **Real-World Evidence (RWE)** research cohorts while enforcing privacy-by-design (**GDPR / RGPD**) and clinical data quality governance (**OHDSI Data Quality Dashboard** standards).

### Core Stack

| Layer / Concern | Technology |
| :--- | :--- |
| Ingestion & Privacy (RGPD) | Python, `pandas`, `pyarrow` (Snappy Parquet), salted `SHA-256` |
| Analytical Engine & Warehouse | DuckDB (`data/warehouse/omop_cdm.duckdb`) |
| Transformation & Vocabulary Mapping | dbt Core + `dbt-duckdb` (OMOP CDM v5.4, SNOMED-CT, RxNorm, LOINC, UCUM) |
| Clinical Quality & Testing | `pytest`, dbt generic schema tests, OHDSI DQD singular tests + Quarantine tables |
| Interactive Clinical Dashboard | Streamlit + Altair (`src/app_dashboard.py`, read-only DuckDB connection) |
| Automation & CI | `Makefile`, `ruff`, GitHub Actions (`.github/workflows/ci.yml`) |

---

## Architecture: Raw → Bronze (RGPD) → Silver (OMOP CDM v5.4) → Gold (RWE) → Dashboard

```mermaid
flowchart LR
    subgraph RAW["1. Raw Layer (Synthea EHR CSVs)"]
        R1["patients.csv"]
        R2["encounters.csv"]
        R3["conditions.csv"]
        R4["medications.csv"]
        R5["observations.csv"]
    end

    subgraph BRONZE["2. Bronze Layer (GDPR / RGPD Privacy)"]
        P["src/ingestion/pseudonymize.py\nStrip PII + Salted SHA-256 IDs"]
        B["data/bronze/*.parquet\nIdempotent Snappy Parquet"]
        PT["pytest: test_pseudonymize.py\nZero PII Leak Verification"]
        P --> B
        B -.-> PT
    end

    subgraph SILVER["3. Silver Layer (dbt Core + DuckDB)"]
        STG["staging.stg_synthea__*\nread_parquet + Type Casting"]
        VOC["vocab.concept_mapping_snomed\nSNOMED / RxNorm / LOINC / UCUM"]
        Q["quarantine.*\nInvalid Visits & Implausible Labs"]
        CDM["cdm.* (OMOP CDM v5.4)\nperson, visit_occurrence,\ncondition_occurrence,\ndrug_exposure, measurement"]
        DQD["OHDSI DQD Tests\nassert_visit_after_birth\nassert_measurement_physiological_bounds"]

        STG --> Q
        STG --> CDM
        VOC --> Q
        VOC --> CDM
        Q -- "Anti-Join (Zero Silent Loss)" --> CDM
        CDM -.-> DQD
    end

    subgraph GOLD["4. Gold Layer (Real-World Evidence)"]
        G1["marts_rwe.cohort_diabetes_t2\nT2DM Cohort, Latest HbA1c,\nGlycemic Control & Active Meds"]
    end

    subgraph SERVING["5. Serving Layer (Analytics UI)"]
        UI["src/app_dashboard.py\nStreamlit Interactive RWE Dashboard\nKPIs, HbA1c Distribution & Table Explorer"]
    end

    RAW --> P
    B --> STG
    CDM --> G1
    CDM --> UI
    Q --> UI
    G1 --> UI
```

---

## Dashboard Preview

The interactive Streamlit dashboard (`src/app_dashboard.py`) connects directly to `data/warehouse/omop_cdm.duckdb` in read-only mode, displaying top-level pseudonymized clinical KPIs, an interactive HbA1c distribution histogram with ADA clinical thresholds (`5.7%`, `6.5%`, `7.0%`), and filterable inspectors for `cdm.person`, `cdm.visit_occurrence`, and `marts_rwe.cohort_diabetes_t2`.

![EHDS OMOP CDM v5.4 Clinical RWE Dashboard](docs/images/dashboard_preview.png)

---

## Key Engineering Highlights

### 1. Privacy-by-Design (GDPR / RGPD & EHDS Secondary Use)
- **Strict PII Denylist (`src/ingestion/pseudonymize.py`)**: Automatically removes direct and fine-grained geographic identifiers (`SSN`, `CPF`, `DRIVERS`, `PASSPORT`, `PREFIX`, `FIRST`, `MIDDLE`, `LAST`, `SUFFIX`, `MAIDEN`, `BIRTHPLACE`, `ADDRESS`, `ZIP`, `LAT`, `LON`, `email`, `phone`) before data is persisted to Bronze.
- **Deterministic Salted SHA-256 Pseudonymization**: Replaces patient identifiers across all 5 clinical tables using a secret salt read from `EHDS_PSEUDONYM_SALT` (with a logged development fallback), preserving cross-table longitudinal joinability without exposing raw patient IDs.
- **Idempotent Atomic Writes (`src/ingestion/ingest_synthea.py`)**: Reads raw codes strictly as strings (`dtype=str`) to prevent leading-zero/code corruption and writes Parquet files atomically (`.parquet.tmp` → rename).

### 2. OMOP CDM v5.4 Standardization
- **Vocabulary Seed (`dbt_omop/seeds/concept_mapping_snomed.csv`)**: Maps Synthea source codes to standard OHDSI Athena `concept_id`s across Gender, Race, Ethnicity, Visit, Condition (SNOMED-CT), Drug (RxNorm), Measurement (LOINC), and Unit (UCUM).
- **5 Core OMOP CDM v5.4 Tables (`schema: cdm`)**:
  - `cdm.person` (pseudonymized SHA-256 stored in `person_source_value`)
  - `cdm.visit_occurrence` (including `preceding_visit_occurrence_id` lineage)
  - `cdm.condition_occurrence`
  - `cdm.drug_exposure`
  - `cdm.measurement` (strictly separating `laboratory`/`vital-signs` from `social-history`)

### 3. Clinical Data Quality (OHDSI DQD) & Auditable Quarantine Pattern
To prove that clinical data quality gates actively detect real-world EHR defects, the synthetic generator (`src/ingestion/generate_sample_synthea.py`) intentionally injects **2 clinical anomalies**:
1. **Temporal plausibility violation**: An encounter dated 2 years before the patient's `BIRTHDATE` (`plausibleDuringLife`).
2. **Atemporal physiological violation**: An impossible HbA1c measurement of `99.0%` (`plausibleValueRange`).

Rather than silently dropping defective clinical records, the pipeline routes them into dedicated audit tables in the `quarantine` schema:
- `quarantine.quarantine_invalid_visits`
- `quarantine.quarantine_invalid_measurements`

Core OMOP tables anti-join against `quarantine.*`, guaranteeing:
- **Zero silent data loss**: `count(bronze) == count(cdm) + count(quarantine)`
- **100% passing OHDSI DQD singular tests** (`assert_visit_after_birth.sql` and `assert_measurement_physiological_bounds.sql`) on `cdm.*`
- Full traceability for clinical data stewards.

### 4. Real-World Evidence (RWE) Gold Cohort & Interactive Dashboard
- **`marts_rwe.cohort_diabetes_t2`**: Analytical table listing OMOP Type 2 Diabetes Mellitus patients (`concept_id = 201826`, SNOMED `44054006`) with:
  - Diagnosis date, demographics, and hypertension comorbidity flag
  - Latest valid HbA1c value (`concept_id = 3004410`, LOINC `4548-4`), date, and longitudinal measurement count
  - ADA/EASD glycemic control tier (`Controlled (<7.0%)`, `Suboptimal (7.0-7.9%)`, `Uncontrolled (>=8.0%)`)
  - Count of active medications (`active_medication_count`) and active Metformin/Insulin therapy flags
- **`src/app_dashboard.py`**: Interactive Streamlit app querying `data/warehouse/omop_cdm.duckdb` in read-only mode with KPI metrics, HbA1c distribution analytics, interactive table filters, and pseudonymized CSV export.

---

## Repository Structure

```text
ehds-omop-clinical-pipeline/
├── .github/workflows/ci.yml             # Automated CI: ruff + pytest + dbt build
├── Makefile                             # Developer & CI orchestration commands
├── pyproject.toml                       # PEP 621 project metadata & dependencies
├── docs/
│   └── images/
│       └── dashboard_preview.png        # Screenshot of the Streamlit RWE dashboard
├── data/
│   ├── raw/                             # Untracked Synthea CSV source files
│   ├── bronze/                          # Untracked pseudonymized Snappy Parquet files
│   └── warehouse/                       # Untracked local DuckDB warehouse (omop_cdm.duckdb)
├── src/
│   ├── app_dashboard.py                 # Interactive Streamlit dashboard (DuckDB read-only)
│   └── ingestion/
│       ├── generate_sample_synthea.py   # Official Synthea schema generator + 2 DQ anomalies
│       ├── pseudonymize.py              # GDPR/RGPD PII stripping & salted SHA-256 hashing
│       └── ingest_synthea.py            # Idempotent CSV -> Bronze Parquet ingestion
├── dbt_omop/
│   ├── dbt_project.yml
│   ├── profiles.yml
│   ├── macros/generate_schema_name.sql
│   ├── seeds/concept_mapping_snomed.csv # OMOP CDM v5.4 vocabulary crosswalk
│   ├── models/
│   │   ├── staging/                     # Bronze Parquet readers (DuckDB read_parquet)
│   │   ├── quarantine/                  # Auditable clinical anomaly quarantine tables
│   │   ├── omop_cdm/                    # 5 core OMOP CDM v5.4 tables + _omop_schema.yml
│   │   └── marts_rwe/                   # Gold RWE cohort (cohort_diabetes_t2.sql)
│   └── tests/                           # OHDSI DQD clinical plausibility singular tests
└── tests/
    └── test_pseudonymize.py             # Pytest suite for privacy, hashing & idempotency
```

---

## How to Run

### 1. Environment Setup
```bash
git clone https://github.com/ed10984/ehds-omop-clinical-pipeline.git
cd ehds-omop-clinical-pipeline
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Set a pseudonymization salt (recommended outside local dev):
```bash
export EHDS_PSEUDONYM_SALT="your-secure-random-salt"
```

### 2. Run the Full Pipeline
```bash
# Generate synthetic Synthea CSVs (100 patients + 2 intentional clinical errors)
make generate-sample

# Pseudonymize & ingest Raw CSVs -> Bronze Parquet (GDPR/RGPD)
make ingest

# Build & test DuckDB warehouse (vocab, staging, quarantine, OMOP CDM v5.4, Gold RWE)
make dbt-build

# Run privacy, hashing, and ingestion tests
make test

# Or run the entire pipeline end-to-end
make pipeline
```

### 3. Launch the Interactive Dashboard
```bash
make dashboard
```
Open **`http://localhost:8501`** in your browser to explore KPIs, the HbA1c distribution chart, and the `person`, `visit_occurrence`, and `cohort_diabetes_t2` tables.

### 4. Query the Gold RWE Cohort Directly in DuckDB
```bash
.venv/bin/python -c "
import duckdb
con = duckdb.connect('data/warehouse/omop_cdm.duckdb', read_only=True)
print(con.sql('SELECT * FROM marts_rwe.cohort_diabetes_t2 LIMIT 10'))
"
```

---

## Testing & Continuous Integration

Every push and pull request runs `.github/workflows/ci.yml`:
1. **Static Analysis (`ruff`)**: Enforces clean Python style and imports across `src/` and `tests/`.
2. **Privacy & Ingestion Suite (`pytest`)**: Verifies SHA-256 determinism, salt handling, strict absence of PII columns and values in Bronze Parquet, cross-table hash integrity, and ingestion idempotency.
3. **dbt Build (`dbt build`)**: Executes `vocab` seed, `staging` views, `quarantine` audit tables, `cdm` OMOP v5.4 tables, `marts_rwe` Gold cohort, all generic schema tests (`not_null`, `unique`, `relationships`), and both OHDSI DQD clinical plausibility singular tests.

---

## Author

Maintained by **[@ed10984](https://github.com/ed10984)** — Repository: [github.com/ed10984/ehds-omop-clinical-pipeline](https://github.com/ed10984/ehds-omop-clinical-pipeline)
