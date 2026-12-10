-- Gold Layer (Real-World Evidence Mart): Type 2 Diabetes Mellitus Cohort
-- Lists OMOP patients diagnosed with Type 2 Diabetes Mellitus (concept_id 201826,
-- SNOMED 44054006), their most recent valid HbA1c measurement (concept_id 3004410,
-- LOINC 4548-4), glycemic control stratification, comorbidities, and count of
-- active medications.

with t2dm_patients as (
    select
        person_id,
        min(condition_start_date) as diabetes_diagnosis_date
    from {{ ref('condition_occurrence') }}
    where condition_concept_id = 201826 -- Type 2 diabetes mellitus (SNOMED 44054006)
    group by person_id
),

hypertension_patients as (
    select distinct person_id
    from {{ ref('condition_occurrence') }}
    where condition_concept_id = 320128 -- Essential hypertension (SNOMED 59621000)
),

hba1c_ranked as (
    select
        person_id,
        measurement_date,
        value_as_number,
        row_number() over (
            partition by person_id
            order by measurement_datetime desc, measurement_id desc
        ) as rn,
        count(*) over (partition by person_id) as hba1c_measurement_count
    from {{ ref('measurement') }}
    where measurement_concept_id = 3004410 -- Hemoglobin A1c (LOINC 4548-4)
      and value_as_number is not null
),

latest_hba1c as (
    select
        person_id,
        value_as_number as latest_hba1c_value,
        measurement_date as latest_hba1c_date,
        hba1c_measurement_count
    from hba1c_ranked
    where rn = 1
),

active_medications as (
    select
        person_id,
        count(distinct drug_concept_id) as active_medication_count,
        max(case when drug_concept_id = 1503297 then 1 else 0 end) = 1 as has_active_metformin,
        max(case when drug_concept_id = 1502905 then 1 else 0 end) = 1 as has_active_insulin
    from {{ ref('drug_exposure') }}
    where verbatim_end_date is null
       or verbatim_end_date >= current_date
    group by person_id
)

select
    p.person_id,
    p.gender_concept_id,
    p.gender_source_value,
    p.year_of_birth,
    cast(extract(year from current_date) - p.year_of_birth as integer) as age_years,
    t.diabetes_diagnosis_date,
    h.latest_hba1c_value,
    h.latest_hba1c_date,
    coalesce(h.hba1c_measurement_count, 0) as hba1c_measurement_count,
    case
        when h.latest_hba1c_value is null then 'No HbA1c recorded'
        when h.latest_hba1c_value < 7.0 then 'Controlled (<7.0%)'
        when h.latest_hba1c_value < 8.0 then 'Suboptimal (7.0-7.9%)'
        else 'Uncontrolled (>=8.0%)'
    end as glycemic_control_category,
    coalesce(am.active_medication_count, 0) as active_medication_count,
    coalesce(am.has_active_metformin, false) as has_active_metformin,
    coalesce(am.has_active_insulin, false) as has_active_insulin,
    htn.person_id is not null as has_hypertension_comorbidity
from t2dm_patients t
inner join {{ ref('person') }} p
    on t.person_id = p.person_id
left join latest_hba1c h
    on t.person_id = h.person_id
left join active_medications am
    on t.person_id = am.person_id
left join hypertension_patients htn
    on t.person_id = htn.person_id
order by p.person_id
