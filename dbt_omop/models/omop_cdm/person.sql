with patients as (
    select *
    from {{ ref('stg_synthea__patients') }}
),

concept_map as (
    select *
    from {{ ref('concept_mapping_snomed') }}
),

gender_map as (
    select upper(source_code) as source_code, target_concept_id
    from concept_map
    where domain = 'Gender'
),

race_map as (
    select lower(source_code) as source_code, target_concept_id
    from concept_map
    where domain = 'Race'
),

ethnicity_map as (
    select lower(source_code) as source_code, target_concept_id
    from concept_map
    where domain = 'Ethnicity'
)

select
    cast(row_number() over (order by p.patient_hash_id) as bigint) as person_id,
    coalesce(g.target_concept_id, 0) as gender_concept_id,
    cast(extract(year from p.birth_date) as integer) as year_of_birth,
    cast(extract(month from p.birth_date) as integer) as month_of_birth,
    cast(extract(day from p.birth_date) as integer) as day_of_birth,
    cast(p.birth_date as timestamp) as birth_datetime,
    coalesce(r.target_concept_id, 0) as race_concept_id,
    coalesce(e.target_concept_id, 0) as ethnicity_concept_id,
    cast(null as bigint) as location_id,
    cast(null as bigint) as provider_id,
    cast(null as bigint) as care_site_id,
    p.patient_hash_id as person_source_value,
    p.gender_source_value,
    cast(0 as integer) as gender_source_concept_id,
    p.race_source_value,
    cast(0 as integer) as race_source_concept_id,
    p.ethnicity_source_value,
    cast(0 as integer) as ethnicity_source_concept_id
from patients p
left join gender_map g
    on p.gender_source_value = g.source_code
left join race_map r
    on p.race_source_value = r.source_code
left join ethnicity_map e
    on p.ethnicity_source_value = e.source_code
