with conditions as (
    select c.*
    from {{ ref('stg_synthea__conditions') }} c
    where not exists (
        select 1
        from {{ ref('quarantine_invalid_visits') }} q
        where q.encounter_id = c.encounter_id
    )
),

persons as (
    select person_id, person_source_value
    from {{ ref('person') }}
),

visits as (
    select visit_occurrence_id
    from {{ ref('visit_occurrence') }}
),

condition_map as (
    select source_code, target_concept_id
    from {{ ref('concept_mapping_snomed') }}
    where domain = 'Condition'
)

select
    cast(
        row_number() over (
            order by
                c.patient_hash_id,
                c.encounter_id,
                c.condition_start_date,
                c.condition_code
        ) as bigint
    ) as condition_occurrence_id,
    p.person_id,
    coalesce(cm.target_concept_id, 0) as condition_concept_id,
    c.condition_start_date,
    cast(c.condition_start_date as timestamp) as condition_start_datetime,
    c.condition_end_date,
    cast(c.condition_end_date as timestamp) as condition_end_datetime,
    cast(32817 as integer) as condition_type_concept_id,
    cast(0 as integer) as condition_status_concept_id,
    cast(null as varchar) as stop_reason,
    cast(null as bigint) as provider_id,
    v.visit_occurrence_id,
    cast(null as bigint) as visit_detail_id,
    c.condition_code as condition_source_value,
    cast(0 as integer) as condition_source_concept_id,
    cast(null as varchar) as condition_status_source_value
from conditions c
inner join persons p
    on c.patient_hash_id = p.person_source_value
left join visits v
    on cast(hash(c.encounter_id) >> 1 as bigint) = v.visit_occurrence_id
left join condition_map cm
    on c.condition_code = cm.source_code
