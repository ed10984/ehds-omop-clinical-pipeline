with source as (
    select *
    from read_parquet('{{ var("bronze_dir") }}/encounters.parquet')
)

select
    cast("Id" as varchar) as encounter_id,
    cast("PATIENT" as varchar) as patient_hash_id,
    cast("ORGANIZATION" as varchar) as organization_id,
    cast("PROVIDER" as varchar) as provider_source_id,
    cast("PAYER" as varchar) as payer_id,
    try_cast("START" as timestamp) as visit_start_datetime,
    try_cast("STOP" as timestamp) as visit_end_datetime,
    lower(trim(cast("ENCOUNTERCLASS" as varchar))) as encounter_class,
    trim(cast("CODE" as varchar)) as encounter_code,
    cast("DESCRIPTION" as varchar) as encounter_description,
    try_cast("BASE_ENCOUNTER_COST" as double) as base_encounter_cost,
    try_cast("TOTAL_CLAIM_COST" as double) as total_claim_cost,
    try_cast("PAYER_COVERAGE" as double) as payer_coverage,
    trim(cast("REASONCODE" as varchar)) as reason_code,
    cast("REASONDESCRIPTION" as varchar) as reason_description
from source
