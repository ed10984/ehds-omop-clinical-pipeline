with source as (
    select *
    from read_parquet('{{ var("bronze_dir") }}/medications.parquet')
)

select
    cast("PATIENT" as varchar) as patient_hash_id,
    cast("PAYER" as varchar) as payer_id,
    cast("ENCOUNTER" as varchar) as encounter_id,
    try_cast("START" as timestamp) as drug_start_datetime,
    try_cast("STOP" as timestamp) as drug_end_datetime,
    trim(cast("CODE" as varchar)) as drug_code,
    cast("DESCRIPTION" as varchar) as drug_description,
    try_cast("BASE_COST" as double) as base_cost,
    try_cast("PAYER_COVERAGE" as double) as payer_coverage,
    try_cast("DISPENSES" as integer) as dispenses,
    try_cast("TOTALCOST" as double) as total_cost,
    trim(cast("REASONCODE" as varchar)) as reason_code,
    cast("REASONDESCRIPTION" as varchar) as reason_description
from source
