-- Clinical Quarantine Table: Physiologically Implausible Measurements
-- (OHDSI DQD: plausibleValueLow / plausibleValueHigh)
-- Captures lab and vital-sign observations outside physiologically plausible bounds
-- for clinical review and auditability.

with observations as (
    select *
    from {{ ref('stg_synthea__observations') }}
    where category in ('laboratory', 'vital-signs')
),

measurement_map as (
    select source_code, target_concept_id
    from {{ ref('concept_mapping_snomed') }}
    where domain = 'Measurement'
),

physiological_bounds as (
    select *
    from (
        values
            (3004410, 'HbA1c (%)',                  2.0,   25.0),
            (3004249, 'Systolic BP (mm[Hg])',      40.0,  300.0),
            (3012888, 'Diastolic BP (mm[Hg])',     20.0,  200.0),
            (3038553, 'BMI (kg/m2)',               10.0,  100.0),
            (3000483, 'Blood Glucose (mg/dL)',     20.0, 1200.0),
            (3027114, 'Total Cholesterol (mg/dL)', 50.0, 1000.0),
            (3016723, 'Creatinine (mg/dL)',         0.1,   30.0)
    ) as t(measurement_concept_id, measurement_label, min_plausible, max_plausible)
)

select
    o.patient_hash_id,
    o.encounter_id,
    o.observation_datetime,
    o.observation_code,
    o.observation_description,
    mm.target_concept_id as measurement_concept_id,
    b.measurement_label,
    o.value_raw,
    o.value_as_number,
    o.unit_source_value,
    b.min_plausible,
    b.max_plausible,
    case
        when o.value_as_number < b.min_plausible then 'below_physiological_min'
        when o.value_as_number > b.max_plausible then 'above_physiological_max'
    end as quarantine_reason,
    'plausibleValueRange' as dqd_check_name,
    current_timestamp as quarantined_at
from observations o
inner join measurement_map mm
    on o.observation_code = mm.source_code
inner join physiological_bounds b
    on mm.target_concept_id = b.measurement_concept_id
where o.value_as_number is not null
  and (
      o.value_as_number < b.min_plausible
      or o.value_as_number > b.max_plausible
  )
