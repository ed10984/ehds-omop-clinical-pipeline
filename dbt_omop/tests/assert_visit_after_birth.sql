-- OHDSI DQD Temporal Plausibility Check (plausibleDuringLife)
-- Fails if any clinical visit starts before the patient's birth date
-- or ends before it starts.

select
    v.visit_occurrence_id,
    v.person_id,
    cast(p.birth_datetime as date) as birth_date,
    v.visit_start_date,
    v.visit_end_date,
    case
        when v.visit_start_date < cast(p.birth_datetime as date)
            then 'visit_before_birth_date'
        when v.visit_end_date < v.visit_start_date
            then 'visit_end_before_start'
    end as violation_reason
from {{ ref('visit_occurrence') }} v
inner join {{ ref('person') }} p
    on v.person_id = p.person_id
where v.visit_start_date < cast(p.birth_datetime as date)
   or v.visit_end_date < v.visit_start_date
