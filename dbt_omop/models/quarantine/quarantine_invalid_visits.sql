-- Clinical Quarantine Table: Temporally Invalid Visits (OHDSI DQD: plausibleDuringLife)
-- Captures encounters that violate patient lifecycle temporal bounds so they are
-- audited for clinical data stewardship rather than silently dropped.

with encounters as (
    select *
    from {{ ref('stg_synthea__encounters') }}
),

patients as (
    select
        patient_hash_id,
        birth_date,
        death_date
    from {{ ref('stg_synthea__patients') }}
)

select
    e.encounter_id,
    e.patient_hash_id,
    p.birth_date,
    p.death_date,
    e.visit_start_datetime,
    e.visit_end_datetime,
    e.encounter_class,
    e.encounter_code,
    e.encounter_description,
    case
        when cast(e.visit_start_datetime as date) < p.birth_date
            then 'visit_before_birth_date'
        when e.visit_end_datetime is not null and e.visit_end_datetime < e.visit_start_datetime
            then 'visit_end_before_start'
        when p.death_date is not null and cast(e.visit_start_datetime as date) > p.death_date
            then 'visit_after_death_date'
    end as quarantine_reason,
    'plausibleDuringLife' as dqd_check_name,
    current_timestamp as quarantined_at
from encounters e
inner join patients p
    on e.patient_hash_id = p.patient_hash_id
where cast(e.visit_start_datetime as date) < p.birth_date
   or (e.visit_end_datetime is not null and e.visit_end_datetime < e.visit_start_datetime)
   or (p.death_date is not null and cast(e.visit_start_datetime as date) > p.death_date)
