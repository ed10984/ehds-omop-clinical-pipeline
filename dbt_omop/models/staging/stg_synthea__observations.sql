with source as (
    select *
    from read_parquet('{{ var("bronze_dir") }}/observations.parquet')
)

select
    try_cast("DATE" as timestamp) as observation_datetime,
    cast("PATIENT" as varchar) as patient_hash_id,
    cast("ENCOUNTER" as varchar) as encounter_id,
    lower(trim(cast("CATEGORY" as varchar))) as category,
    trim(cast("CODE" as varchar)) as observation_code,
    cast("DESCRIPTION" as varchar) as observation_description,
    cast("VALUE" as varchar) as value_raw,
    case
        when lower(trim(cast("TYPE" as varchar))) = 'numeric'
            then try_cast("VALUE" as double)
        else null
    end as value_as_number,
    trim(cast("UNITS" as varchar)) as unit_source_value,
    lower(trim(cast("TYPE" as varchar))) as value_type
from source
