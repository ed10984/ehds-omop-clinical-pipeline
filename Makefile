.PHONY: help generate-sample ingest dbt-build test lint pipeline

VENV_BIN := $(CURDIR)/.venv/bin
PYTHON   := $(if $(wildcard $(VENV_BIN)/python),$(VENV_BIN)/python,python)
DBT      := $(if $(wildcard $(VENV_BIN)/dbt),$(VENV_BIN)/dbt,dbt)
PYTEST   := $(if $(wildcard $(VENV_BIN)/pytest),$(VENV_BIN)/pytest,pytest)
RUFF     := $(if $(wildcard $(VENV_BIN)/ruff),$(VENV_BIN)/ruff,ruff)

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

generate-sample: ## Generate synthetic Synthea CSV files in data/raw/
	$(PYTHON) -m src.ingestion.generate_sample_synthea

ingest: ## Run GDPR pseudonymization and idempotent Bronze Parquet ingestion
	$(PYTHON) -m src.ingestion.ingest_synthea

dbt-build: ## Run dbt seed, staging, quarantine, OMOP CDM v5.4, RWE marts, and all tests
	cd dbt_omop && $(DBT) build --profiles-dir . --no-version-check

test: ## Run Python unit and privacy tests with pytest
	$(PYTEST) -v

lint: ## Run static code quality checks with ruff
	$(RUFF) check src tests

pipeline: generate-sample ingest dbt-build test ## Run the full end-to-end clinical pipeline
