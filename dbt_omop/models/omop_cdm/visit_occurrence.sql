with encounters as (
    select e.*
    from {{ ref('stg_synthea__encounters') }} e
    where not exists (
        select 1
        from {{ ref('quarantine_invalid_visits') }} q
        where q.encounter_id = e.encounter_id
    )
),

persons as (
    select person_id, person_source_value
    from {{ ref('person') }}
),

visit_map as (
    select lower(source_code) as source_code, target_concept_id
    from {{ ref('concept_mapping_snomed') }}
    where domain = 'Visit'
),

visits_base as (
    select
        cast(hash(e.encounter_id) >> 1 as bigint) as visit_occurrence_id,
        p.person_id,
        coalesce(vm.target_concept_id, 0) as visit_concept_id,
        cast(e.visit_start_datetime as date) as visit_start_date,
        e.visit_start_datetime,
        cast(coalesce(e.visit_end_datetime, e.visit_start_datetime) as date) as visit_end_date,
        coalesce(e.visit_end_datetime, e.visit_start_datetime) as visit_end_datetime,
        cast(32817 as integer) as visit_type_concept_id,
        cast(null as bigint) as provider_id,
        cast(null as bigint) as care_site_id,
        e.encounter_class as visit_source_value,
        cast(0 as integer) as visit_source_concept_id,
        cast(0 as integer) as admitted_from_concept_id,
        cast(null as varchar) as admitted_from_source_value,
        cast(0 as integer) as discharged_to_concept_id,
        cast(null as varchar) as discharged_to_source_value
    from encounters e
    inner join persons p
        on e.patient_hash_id = p.person_source_value
    left join visit_map vm
        on e.encounter_class = vm.source_code
)

select
    visit_occurrence_id,
    person_id,
    visit_concept_id,
    visit_start_date,
    visit_start_datetime,
    visit_end_date,
    visit_end_datetime,
    visit_type_concept_id,
    provider_id,
    care_site_id,
    visit_source_value,
    visit_source_concept_id,
    admitted_from_concept_id,
    admitted_from_source_value,
    discharged_to_concept_id,
    discharged_to_source_value,
    lag(visit_occurrence_id) over (
        partition by person_id
        order by visit_start_datetime, visit_occurrence_id
    ) as preceding_visit_occurrence_id
from visits_base
