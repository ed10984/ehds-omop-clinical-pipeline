-- OHDSI DQD Atemporal Plausibility Check (plausibleValueLow / plausibleValueHigh)
-- Fails if any clinical measurement falls outside physiologically plausible bounds
-- for its OMOP standard measurement_concept_id.

with physiological_bounds as (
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
    m.measurement_id,
    m.person_id,
    m.visit_occurrence_id,
    m.measurement_concept_id,
    m.measurement_source_value,
    b.measurement_label,
    m.measurement_date,
    m.value_as_number,
    m.unit_source_value,
    b.min_plausible,
    b.max_plausible
from {{ ref('measurement') }} m
inner join physiological_bounds b
    on m.measurement_concept_id = b.measurement_concept_id
where m.value_as_number is not null
  and (
      m.value_as_number < b.min_plausible
      or m.value_as_number > b.max_plausible
  )
