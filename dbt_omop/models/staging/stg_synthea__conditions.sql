with source as (
    select *
    from read_parquet('{{ var("bronze_dir") }}/conditions.parquet')
)

select
    cast("PATIENT" as varchar) as patient_hash_id,
    cast("ENCOUNTER" as varchar) as encounter_id,
    try_cast("START" as date) as condition_start_date,
    try_cast("STOP" as date) as condition_end_date,
    cast("SYSTEM" as varchar) as code_system,
    trim(cast("CODE" as varchar)) as condition_code,
    cast("DESCRIPTION" as varchar) as condition_description
from source
