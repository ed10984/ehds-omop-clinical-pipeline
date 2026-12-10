with observations as (
    select o.*
    from {{ ref('stg_synthea__observations') }} o
    where o.category in ('laboratory', 'vital-signs')
      and not exists (
          select 1
          from {{ ref('quarantine_invalid_visits') }} qv
          where qv.encounter_id = o.encounter_id
      )
      and not exists (
          select 1
          from {{ ref('quarantine_invalid_measurements') }} qm
          where qm.patient_hash_id = o.patient_hash_id
            and qm.encounter_id = o.encounter_id
            and qm.observation_datetime = o.observation_datetime
            and qm.observation_code = o.observation_code
            and qm.value_raw = o.value_raw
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

measurement_map as (
    select source_code, target_concept_id
    from {{ ref('concept_mapping_snomed') }}
    where domain = 'Measurement'
),

unit_map as (
    select source_code, target_concept_id
    from {{ ref('concept_mapping_snomed') }}
    where domain = 'Unit'
)

select
    cast(
        row_number() over (
            order by
                o.patient_hash_id,
                o.encounter_id,
                o.observation_datetime,
                o.observation_code,
                o.value_raw
        ) as bigint
    ) as measurement_id,
    p.person_id,
    coalesce(mm.target_concept_id, 0) as measurement_concept_id,
    cast(o.observation_datetime as date) as measurement_date,
    o.observation_datetime as measurement_datetime,
    strftime(o.observation_datetime, '%H:%M:%S') as measurement_time,
    cast(32817 as integer) as measurement_type_concept_id,
    cast(4172703 as integer) as operator_concept_id,
    o.value_as_number,
    cast(null as integer) as value_as_concept_id,
    coalesce(um.target_concept_id, 0) as unit_concept_id,
    cast(null as double) as range_low,
    cast(null as double) as range_high,
    cast(null as bigint) as provider_id,
    v.visit_occurrence_id,
    cast(null as bigint) as visit_detail_id,
    o.observation_code as measurement_source_value,
    cast(0 as integer) as measurement_source_concept_id,
    o.unit_source_value,
    cast(0 as integer) as unit_source_concept_id,
    o.value_raw as value_source_value,
    cast(null as bigint) as measurement_event_id,
    cast(null as integer) as meas_event_field_concept_id
from observations o
inner join persons p
    on o.patient_hash_id = p.person_source_value
left join visits v
    on cast(hash(o.encounter_id) >> 1 as bigint) = v.visit_occurrence_id
left join measurement_map mm
    on o.observation_code = mm.source_code
left join unit_map um
    on o.unit_source_value = um.source_code
