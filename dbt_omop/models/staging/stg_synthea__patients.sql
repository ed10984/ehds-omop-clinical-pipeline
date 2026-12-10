with source as (
    select *
    from read_parquet('{{ var("bronze_dir") }}/patients.parquet')
)

select
    cast("Id" as varchar) as patient_hash_id,
    try_cast("BIRTHDATE" as date) as birth_date,
    try_cast("DEATHDATE" as date) as death_date,
    upper(trim(cast("GENDER" as varchar))) as gender_source_value,
    lower(trim(cast("RACE" as varchar))) as race_source_value,
    lower(trim(cast("ETHNICITY" as varchar))) as ethnicity_source_value,
    cast("MARITAL" as varchar) as marital_status,
    cast("CITY" as varchar) as city,
    cast("STATE" as varchar) as state,
    cast("COUNTY" as varchar) as county,
    cast("FIPS" as varchar) as fips,
    try_cast("HEALTHCARE_EXPENSES" as double) as healthcare_expenses,
    try_cast("HEALTHCARE_COVERAGE" as double) as healthcare_coverage,
    try_cast("INCOME" as integer) as income
from source
