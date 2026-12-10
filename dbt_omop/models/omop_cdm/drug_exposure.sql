with medications as (
    select m.*
    from {{ ref('stg_synthea__medications') }} m
    where not exists (
        select 1
        from {{ ref('quarantine_invalid_visits') }} q
        where q.encounter_id = m.encounter_id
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

drug_map as (
    select source_code, target_concept_id
    from {{ ref('concept_mapping_snomed') }}
    where domain = 'Drug'
)

select
    cast(
        row_number() over (
            order by
                m.patient_hash_id,
                m.encounter_id,
                m.drug_start_datetime,
                m.drug_code
        ) as bigint
    ) as drug_exposure_id,
    p.person_id,
    coalesce(dm.target_concept_id, 0) as drug_concept_id,
    cast(m.drug_start_datetime as date) as drug_exposure_start_date,
    m.drug_start_datetime as drug_exposure_start_datetime,
    coalesce(
        cast(m.drug_end_datetime as date),
        cast(m.drug_start_datetime as date) + (greatest(coalesce(m.dispenses, 1), 1) * 30)
    ) as drug_exposure_end_date,
    m.drug_end_datetime as drug_exposure_end_datetime,
    cast(m.drug_end_datetime as date) as verbatim_end_date,
    cast(32817 as integer) as drug_type_concept_id,
    cast(null as varchar) as stop_reason,
    greatest(coalesce(m.dispenses, 1) - 1, 0) as refills,
    cast(coalesce(m.dispenses, 1) as double) as quantity,
    case
        when m.drug_end_datetime is not null
            then greatest(
                cast(datediff('day', cast(m.drug_start_datetime as date), cast(m.drug_end_datetime as date)) as integer),
                1
            )
        else greatest(coalesce(m.dispenses, 1), 1) * 30
    end as days_supply,
    cast(null as varchar) as sig,
    cast(0 as integer) as route_concept_id,
    cast(null as varchar) as lot_number,
    cast(null as bigint) as provider_id,
    v.visit_occurrence_id,
    cast(null as bigint) as visit_detail_id,
    m.drug_code as drug_source_value,
    cast(0 as integer) as drug_source_concept_id,
    cast(null as varchar) as route_source_value,
    cast(null as varchar) as dose_unit_source_value
from medications m
inner join persons p
    on m.patient_hash_id = p.person_source_value
left join visits v
    on cast(hash(m.encounter_id) >> 1 as bigint) = v.visit_occurrence_id
left join drug_map dm
    on m.drug_code = dm.source_code
