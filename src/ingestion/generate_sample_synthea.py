"""Generate synthetic clinical CSV datasets following the official Synthea schema.

Produces 5 CSV files in ``data/raw/``:
- ``patients.csv``
- ``encounters.csv``
- ``conditions.csv``
- ``medications.csv``
- ``observations.csv``

Includes real SNOMED-CT, RxNorm, and LOINC terminology codes for Type 2 Diabetes
Mellitus, Essential Hypertension, and Hemoglobin A1c, plus 2 intentional clinical
data-quality errors for downstream validation testing:
1. An encounter dated before the patient's date of birth (temporal plausibility error).
2. A physiologically impossible HbA1c observation of 99.0% (atemporal plausibility error).
"""

from __future__ import annotations

import argparse
import csv
import random
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

SNOMED_SYSTEM = "http://snomed.info/sct"

PATIENTS_HEADERS = [
    "Id",
    "BIRTHDATE",
    "DEATHDATE",
    "SSN",
    "DRIVERS",
    "PASSPORT",
    "PREFIX",
    "FIRST",
    "MIDDLE",
    "LAST",
    "SUFFIX",
    "MAIDEN",
    "MARITAL",
    "RACE",
    "ETHNICITY",
    "GENDER",
    "BIRTHPLACE",
    "ADDRESS",
    "CITY",
    "STATE",
    "COUNTY",
    "FIPS",
    "ZIP",
    "LAT",
    "LON",
    "HEALTHCARE_EXPENSES",
    "HEALTHCARE_COVERAGE",
    "INCOME",
]

ENCOUNTERS_HEADERS = [
    "Id",
    "START",
    "STOP",
    "PATIENT",
    "ORGANIZATION",
    "PROVIDER",
    "PAYER",
    "ENCOUNTERCLASS",
    "CODE",
    "DESCRIPTION",
    "BASE_ENCOUNTER_COST",
    "TOTAL_CLAIM_COST",
    "PAYER_COVERAGE",
    "REASONCODE",
    "REASONDESCRIPTION",
]

CONDITIONS_HEADERS = [
    "START",
    "STOP",
    "PATIENT",
    "ENCOUNTER",
    "SYSTEM",
    "CODE",
    "DESCRIPTION",
]

MEDICATIONS_HEADERS = [
    "START",
    "STOP",
    "PATIENT",
    "PAYER",
    "ENCOUNTER",
    "CODE",
    "DESCRIPTION",
    "BASE_COST",
    "PAYER_COVERAGE",
    "DISPENSES",
    "TOTALCOST",
    "REASONCODE",
    "REASONDESCRIPTION",
]

OBSERVATIONS_HEADERS = [
    "DATE",
    "PATIENT",
    "ENCOUNTER",
    "CATEGORY",
    "CODE",
    "DESCRIPTION",
    "VALUE",
    "UNITS",
    "TYPE",
]


@dataclass(frozen=True)
class Location:
    city: str
    state: str
    county: str
    fips: str
    zip_code: str
    lat: float
    lon: float


LOCATIONS = [
    Location("Boston", "Massachusetts", "Suffolk County", "25025", "02115", 42.3467, -71.0972),
    Location("Cambridge", "Massachusetts", "Middlesex County", "25017", "02139", 42.3736, -71.1097),
    Location("Worcester", "Massachusetts", "Worcester County", "25027", "01609", 42.2626, -71.8023),
    Location("Springfield", "Massachusetts", "Hampden County", "25013", "01103", 42.1015, -72.5898),
    Location("Lowell", "Massachusetts", "Middlesex County", "25017", "01852", 42.6334, -71.3162),
    Location("Quincy", "Massachusetts", "Norfolk County", "25021", "02169", 42.2529, -71.0023),
    Location("Lynn", "Massachusetts", "Essex County", "25009", "01902", 42.4668, -70.9495),
    Location(
        "Somerville", "Massachusetts", "Middlesex County", "25017", "02143", 42.3876, -71.0995
    ),
]

FIRST_NAMES_F = [
    "Maria",
    "Anna",
    "Sofia",
    "Elena",
    "Clara",
    "Laura",
    "Julia",
    "Hannah",
    "Emma",
    "Olivia",
    "Beatriz",
    "Camila",
    "Isabella",
    "Sarah",
    "Emily",
    "Rachel",
]
FIRST_NAMES_M = [
    "Lucas",
    "Daniel",
    "Gabriel",
    "Mateo",
    "Henrique",
    "David",
    "Thomas",
    "Michael",
    "James",
    "Robert",
    "Carlos",
    "Rafael",
    "Arthur",
    "Benjamin",
    "Samuel",
    "William",
]
MIDDLE_NAMES = [
    "Marie",
    "Lee",
    "Grace",
    "James",
    "Alexander",
    "Rose",
    "Joseph",
    "Claire",
    "Edward",
    "Louise",
]
LAST_NAMES = [
    "Silva",
    "Santos",
    "Miller",
    "Anderson",
    "Taylor",
    "Martinez",
    "Hernandez",
    "Clark",
    "Lewis",
    "Walker",
    "Young",
    "King",
    "Wright",
    "Lopez",
    "Hill",
    "Green",
    "Baker",
    "Adams",
    "Nelson",
    "Carter",
]
STREETS = [
    "Main St",
    "Beacon St",
    "Commonwealth Ave",
    "Boylston St",
    "Elm St",
    "Oak Ave",
    "Harvard St",
    "Washington St",
    "Pleasant St",
    "Park Dr",
]

RACES = ["white", "black", "asian", "native", "other"]
RACE_WEIGHTS = [0.68, 0.14, 0.11, 0.02, 0.05]
ETHNICITIES = ["nonhispanic", "hispanic"]
ETHNICITY_WEIGHTS = [0.84, 0.16]

# Real SNOMED-CT condition codes
COND_T2DM = ("44054006", "Diabetes mellitus type 2 (disorder)")
COND_HTN = ("59621000", "Essential hypertension (disorder)")
COND_PREDIABETES = ("15777000", "Prediabetes (finding)")
COND_HYPERLIPIDEMIA = ("55822004", "Hyperlipidemia (disorder)")
COND_OBESITY = ("414916001", "Obesity (disorder)")
COND_CKD = ("709044004", "Chronic kidney disease (disorder)")
ACUTE_CONDITIONS = [
    ("444814009", "Viral sinusitis (disorder)"),
    ("195662009", "Acute viral pharyngitis (disorder)"),
    ("10509002", "Acute bronchitis (disorder)"),
]

# Real SNOMED-CT encounter codes
ENC_WELLNESS = ("wellness", "162673000", "General examination of patient (procedure)")
ENC_CHECKUP = ("ambulatory", "185349003", "Encounter for check up (procedure)")
ENC_PROBLEM = ("ambulatory", "185347001", "Encounter for problem (procedure)")
ENC_URGENT = ("urgentcare", "702927004", "Urgent care clinic (procedure)")
ENC_EMERGENCY = ("emergency", "50849002", "Emergency room admission (procedure)")
ENC_INPATIENT = ("inpatient", "32485007", "Hospital admission (procedure)")

# Real RxNorm medication codes (code, description, base_cost)
MED_METFORMIN = (
    "860975",
    "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet",
    18.50,
)
MED_INSULIN = (
    "847232",
    "3 ML insulin glargine 100 UNT/ML Pen Injector",
    145.00,
)
MED_LISINOPRIL = ("314076", "Lisinopril 10 MG Oral Tablet", 12.40)
MED_AMLODIPINE = ("197361", "Amlodipine 5 MG Oral Tablet", 14.20)
MED_HCTZ = ("310798", "Hydrochlorothiazide 25 MG Oral Tablet", 10.80)
MED_ATORVASTATIN = ("617314", "Atorvastatin 10 MG Oral Tablet", 16.75)
MED_ACETAMINOPHEN = ("313782", "Acetaminophen 325 MG Oral Tablet", 7.50)

# Real LOINC observation codes
LOINC_HBA1C = ("laboratory", "4548-4", "Hemoglobin A1c/Hemoglobin.total in Blood", "%", "numeric")
LOINC_SBP = ("vital-signs", "8480-6", "Systolic Blood Pressure", "mm[Hg]", "numeric")
LOINC_DBP = ("vital-signs", "8462-4", "Diastolic Blood Pressure", "mm[Hg]", "numeric")
LOINC_BMI = ("vital-signs", "39156-5", "Body Mass Index", "kg/m2", "numeric")
LOINC_GLUCOSE = ("laboratory", "2339-0", "Glucose [Mass/volume] in Blood", "mg/dL", "numeric")
LOINC_CHOL = (
    "laboratory",
    "2093-3",
    "Cholesterol [Mass/volume] in Serum or Plasma",
    "mg/dL",
    "numeric",
)
LOINC_CREAT = (
    "laboratory",
    "2160-0",
    "Creatinine [Mass/volume] in Serum or Plasma",
    "mg/dL",
    "numeric",
)
LOINC_SMOKING = ("social-history", "72166-2", "Tobacco smoking status", "", "text")

SMOKING_STATUSES = [
    "Never smoker",
    "Former smoker",
    "Current every day smoker",
]
SMOKING_WEIGHTS = [0.62, 0.25, 0.13]


def _rand_uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def _fmt_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt_date(d: date) -> str:
    return d.isoformat()


def _random_date_between(rng: random.Random, start: date, end: date) -> date:
    if end <= start:
        return start
    delta_days = (end - start).days
    return start + timedelta(days=rng.randint(0, delta_days))


def _build_observation(
    obs_dt: datetime,
    patient_id: str,
    encounter_id: str,
    loinc_tuple: tuple[str, str, str, str, str],
    value: str,
) -> dict[str, str]:
    category, code, desc, units, obs_type = loinc_tuple
    return {
        "DATE": _fmt_iso(obs_dt),
        "PATIENT": patient_id,
        "ENCOUNTER": encounter_id,
        "CATEGORY": category,
        "CODE": code,
        "DESCRIPTION": desc,
        "VALUE": value,
        "UNITS": units,
        "TYPE": obs_type,
    }


def generate_synthea_dataset(
    output_dir: Path,
    n_patients: int = 100,
    seed: int = 42,
) -> dict[str, object]:
    """Generate realistic Synthea CSV files and return summary metadata."""
    rng = random.Random(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    reference_date = date(2025, 12, 31)

    organizations = [_rand_uuid(rng) for _ in range(5)]
    providers = [_rand_uuid(rng) for _ in range(15)]
    payers = [_rand_uuid(rng) for _ in range(4)]

    patients_rows: list[dict[str, str]] = []
    encounters_rows: list[dict[str, str]] = []
    conditions_rows: list[dict[str, str]] = []
    medications_rows: list[dict[str, str]] = []
    observations_rows: list[dict[str, str]] = []

    patient_birthdates: dict[str, date] = {}
    patient_first_encounter: dict[str, tuple[str, datetime]] = {}

    for idx in range(n_patients):
        patient_id = _rand_uuid(rng)
        gender = rng.choice(["F", "M"])
        first_name = rng.choice(FIRST_NAMES_F if gender == "F" else FIRST_NAMES_M)
        middle_name = rng.choice(MIDDLE_NAMES)
        last_name = rng.choice(LAST_NAMES)
        loc = rng.choice(LOCATIONS)

        # Adult-skewed age distribution (18 to 88 years old) suitable for T2DM/HTN cohorts
        age_years = rng.randint(18, 88)
        birth_year = reference_date.year - age_years
        birth_month = rng.randint(1, 12)
        birth_day = rng.randint(1, 28)
        birthdate = date(birth_year, birth_month, birth_day)
        patient_birthdates[patient_id] = birthdate

        # ~8% deceased among older patients (deathdate strictly after 2022)
        deathdate: date | None = None
        if age_years >= 68 and rng.random() < 0.25:
            earliest_death = max(date(2022, 6, 1), birthdate + timedelta(days=365 * 60))
            if earliest_death < reference_date:
                deathdate = _random_date_between(rng, earliest_death, reference_date)

        prefix = ""
        if age_years >= 18:
            prefix = "Ms." if gender == "F" else "Mr."
        marital = rng.choices(["M", "S", "D", "W"], weights=[0.52, 0.28, 0.12, 0.08])[0]
        if gender == "F" and marital == "M":
            prefix = "Mrs."
            maiden = rng.choice(LAST_NAMES)
        else:
            maiden = ""

        race = rng.choices(RACES, weights=RACE_WEIGHTS)[0]
        ethnicity = rng.choices(ETHNICITIES, weights=ETHNICITY_WEIGHTS)[0]

        ssn = f"{rng.randint(100, 899)}-{rng.randint(10, 99)}-{rng.randint(1000, 9999)}"
        drivers = f"S{rng.randint(10000000, 99999999)}"
        passport = f"X{rng.randint(10000000, 99999999)}X" if rng.random() < 0.65 else ""

        lat = round(loc.lat + rng.uniform(-0.04, 0.04), 6)
        lon = round(loc.lon + rng.uniform(-0.04, 0.04), 6)
        income = rng.randint(24000, 185000)

        # Assign clinical phenotypes based on realistic age-adjusted prevalence
        has_t2dm = rng.random() < (0.45 if age_years >= 45 else 0.18)
        has_htn = rng.random() < (0.58 if age_years >= 45 else 0.22)
        has_prediabetes = (not has_t2dm) and rng.random() < 0.22
        has_hyperlipidemia = rng.random() < (0.45 if (has_t2dm or has_htn) else 0.15)
        has_obesity = rng.random() < (0.40 if has_t2dm else 0.20)
        has_ckd = has_t2dm and has_htn and age_years >= 60 and rng.random() < 0.30

        # Ensure first two patients have predictable baseline cohorts for error injection clarity
        if idx == 1:
            has_t2dm = True

        smoking_status = rng.choices(SMOKING_STATUSES, weights=SMOKING_WEIGHTS)[0]
        payer_id = rng.choice(payers)

        # Generate longitudinal encounters between 2019-01-01 and deathdate/reference_date
        window_start = max(date(2019, 1, 1), birthdate + timedelta(days=365 * 18))
        window_end = deathdate if deathdate is not None else reference_date
        if window_start > window_end:
            window_start = birthdate + timedelta(days=30)

        n_encounters = rng.randint(4, 8) if (has_t2dm or has_htn) else rng.randint(2, 5)
        enc_dates = sorted(
            _random_date_between(rng, window_start, window_end) for _ in range(n_encounters)
        )

        # Track cumulative patient healthcare costs
        total_expenses = 0.0
        total_coverage = 0.0

        # Track whether chronic conditions and chronic meds have been initialized
        chronic_initialized = False
        baseline_bmi = round(
            rng.uniform(30.5, 41.0) if has_obesity else rng.uniform(20.5, 29.4), 1
        )

        for enc_i, enc_date in enumerate(enc_dates):
            encounter_id = _rand_uuid(rng)
            org_id = rng.choice(organizations)
            provider_id = rng.choice(providers)

            start_hour = rng.randint(8, 16)
            start_min = rng.choice([0, 15, 30, 45])
            enc_start = datetime.combine(
                enc_date, time(start_hour, start_min), tzinfo=timezone.utc
            )

            # Determine encounter type and reason
            is_acute = enc_i > 0 and rng.random() < 0.20
            reason_code = ""
            reason_desc = ""
            if enc_i == 0:
                enc_class, enc_code, enc_desc = ENC_WELLNESS
                duration_min = rng.choice([30, 45])
            elif is_acute:
                acute_code, acute_desc = rng.choice(ACUTE_CONDITIONS)
                enc_class, enc_code, enc_desc = rng.choice([ENC_PROBLEM, ENC_URGENT])
                reason_code, reason_desc = acute_code, acute_desc
                duration_min = rng.choice([20, 30, 45])
            elif (has_t2dm or has_htn) and rng.random() < 0.75:
                enc_class, enc_code, enc_desc = ENC_CHECKUP
                if has_t2dm:
                    reason_code, reason_desc = COND_T2DM
                else:
                    reason_code, reason_desc = COND_HTN
                duration_min = rng.choice([25, 30, 40])
            else:
                enc_class, enc_code, enc_desc = ENC_WELLNESS
                duration_min = 30

            enc_stop = enc_start + timedelta(minutes=duration_min)

            if enc_i == 0:
                patient_first_encounter[patient_id] = (encounter_id, enc_start)

            base_cost = round(rng.uniform(85.0, 220.0), 2)
            claim_cost = round(base_cost + rng.uniform(25.0, 180.0), 2)
            payer_cov = round(claim_cost * rng.uniform(0.60, 0.88), 2)
            total_expenses += claim_cost
            total_coverage += payer_cov

            encounters_rows.append(
                {
                    "Id": encounter_id,
                    "START": _fmt_iso(enc_start),
                    "STOP": _fmt_iso(enc_stop),
                    "PATIENT": patient_id,
                    "ORGANIZATION": org_id,
                    "PROVIDER": provider_id,
                    "PAYER": payer_id,
                    "ENCOUNTERCLASS": enc_class,
                    "CODE": enc_code,
                    "DESCRIPTION": enc_desc,
                    "BASE_ENCOUNTER_COST": f"{base_cost:.2f}",
                    "TOTAL_CLAIM_COST": f"{claim_cost:.2f}",
                    "PAYER_COVERAGE": f"{payer_cov:.2f}",
                    "REASONCODE": reason_code,
                    "REASONDESCRIPTION": reason_desc,
                }
            )

            # Record chronic conditions and baseline prescriptions on first encounter
            if not chronic_initialized:
                chronic_initialized = True
                cond_stop = _fmt_date(deathdate) if deathdate else ""
                med_stop = (
                    _fmt_iso(datetime.combine(deathdate, time(12, 0), tzinfo=timezone.utc))
                    if deathdate
                    else ""
                )

                chronic_list: list[tuple[str, str]] = []
                if has_t2dm:
                    chronic_list.append(COND_T2DM)
                if has_htn:
                    chronic_list.append(COND_HTN)
                if has_prediabetes:
                    chronic_list.append(COND_PREDIABETES)
                if has_hyperlipidemia:
                    chronic_list.append(COND_HYPERLIPIDEMIA)
                if has_obesity:
                    chronic_list.append(COND_OBESITY)
                if has_ckd:
                    chronic_list.append(COND_CKD)

                for c_code, c_desc in chronic_list:
                    conditions_rows.append(
                        {
                            "START": _fmt_date(enc_date),
                            "STOP": cond_stop,
                            "PATIENT": patient_id,
                            "ENCOUNTER": encounter_id,
                            "SYSTEM": SNOMED_SYSTEM,
                            "CODE": c_code,
                            "DESCRIPTION": c_desc,
                        }
                    )

                # Chronic medications linked to real SNOMED reason codes
                meds_to_add: list[tuple[tuple[str, str, float], tuple[str, str]]] = []
                if has_t2dm:
                    meds_to_add.append((MED_METFORMIN, COND_T2DM))
                    if rng.random() < 0.28:
                        meds_to_add.append((MED_INSULIN, COND_T2DM))
                if has_htn:
                    htn_med = rng.choice([MED_LISINOPRIL, MED_AMLODIPINE, MED_HCTZ])
                    meds_to_add.append((htn_med, COND_HTN))
                if has_hyperlipidemia:
                    meds_to_add.append((MED_ATORVASTATIN, COND_HYPERLIPIDEMIA))

                for (m_code, m_desc, m_base), (r_code, r_desc) in meds_to_add:
                    dispenses = rng.randint(3, 12)
                    med_total = round(m_base * dispenses, 2)
                    med_cov = round(med_total * rng.uniform(0.65, 0.90), 2)
                    total_expenses += med_total
                    total_coverage += med_cov
                    medications_rows.append(
                        {
                            "START": _fmt_iso(enc_start),
                            "STOP": med_stop,
                            "PATIENT": patient_id,
                            "PAYER": payer_id,
                            "ENCOUNTER": encounter_id,
                            "CODE": m_code,
                            "DESCRIPTION": m_desc,
                            "BASE_COST": f"{m_base:.2f}",
                            "PAYER_COVERAGE": f"{med_cov:.2f}",
                            "DISPENSES": str(dispenses),
                            "TOTALCOST": f"{med_total:.2f}",
                            "REASONCODE": r_code,
                            "REASONDESCRIPTION": r_desc,
                        }
                    )

            # Acute condition + short-term medication
            if is_acute and reason_code:
                resolved_date = min(enc_date + timedelta(days=rng.randint(7, 14)), window_end)
                conditions_rows.append(
                    {
                        "START": _fmt_date(enc_date),
                        "STOP": _fmt_date(resolved_date),
                        "PATIENT": patient_id,
                        "ENCOUNTER": encounter_id,
                        "SYSTEM": SNOMED_SYSTEM,
                        "CODE": reason_code,
                        "DESCRIPTION": reason_desc,
                    }
                )
                m_code, m_desc, m_base = MED_ACETAMINOPHEN
                med_end = datetime.combine(resolved_date, time(18, 0), tzinfo=timezone.utc)
                med_cov = round(m_base * 0.70, 2)
                total_expenses += m_base
                total_coverage += med_cov
                medications_rows.append(
                    {
                        "START": _fmt_iso(enc_start),
                        "STOP": _fmt_iso(med_end),
                        "PATIENT": patient_id,
                        "PAYER": payer_id,
                        "ENCOUNTER": encounter_id,
                        "CODE": m_code,
                        "DESCRIPTION": m_desc,
                        "BASE_COST": f"{m_base:.2f}",
                        "PAYER_COVERAGE": f"{med_cov:.2f}",
                        "DISPENSES": "1",
                        "TOTALCOST": f"{m_base:.2f}",
                        "REASONCODE": reason_code,
                        "REASONDESCRIPTION": reason_desc,
                    }
                )

            # Observations taken during the encounter
            obs_dt = enc_start + timedelta(minutes=10)

            # Blood Pressure (SBP & DBP)
            if has_htn:
                sbp = round(rng.uniform(132.0, 174.0), 1)
                dbp = round(rng.uniform(82.0, 106.0), 1)
            else:
                sbp = round(rng.uniform(104.0, 128.0), 1)
                dbp = round(rng.uniform(64.0, 80.0), 1)

            observations_rows.append(
                _build_observation(obs_dt, patient_id, encounter_id, LOINC_SBP, f"{sbp:.1f}")
            )
            observations_rows.append(
                _build_observation(obs_dt, patient_id, encounter_id, LOINC_DBP, f"{dbp:.1f}")
            )

            # BMI with slight longitudinal variation
            bmi_val = round(max(18.0, baseline_bmi + rng.uniform(-0.8, 0.8)), 1)
            observations_rows.append(
                _build_observation(obs_dt, patient_id, encounter_id, LOINC_BMI, f"{bmi_val:.1f}")
            )

            # HbA1c and Glucose (always for T2DM/prediabetes, periodic for others)
            if has_t2dm:
                hba1c = round(rng.uniform(6.5, 11.4), 1)
                glucose = round(rng.uniform(128.0, 265.0), 1)
                observations_rows.append(
                    _build_observation(
                        obs_dt, patient_id, encounter_id, LOINC_HBA1C, f"{hba1c:.1f}"
                    )
                )
                observations_rows.append(
                    _build_observation(
                        obs_dt, patient_id, encounter_id, LOINC_GLUCOSE, f"{glucose:.1f}"
                    )
                )
            elif has_prediabetes or enc_i == 0:
                hba1c = (
                    round(rng.uniform(5.7, 6.4), 1)
                    if has_prediabetes
                    else round(rng.uniform(4.8, 5.6), 1)
                )
                glucose = (
                    round(rng.uniform(100.0, 125.0), 1)
                    if has_prediabetes
                    else round(rng.uniform(76.0, 99.0), 1)
                )
                observations_rows.append(
                    _build_observation(
                        obs_dt, patient_id, encounter_id, LOINC_HBA1C, f"{hba1c:.1f}"
                    )
                )
                observations_rows.append(
                    _build_observation(
                        obs_dt, patient_id, encounter_id, LOINC_GLUCOSE, f"{glucose:.1f}"
                    )
                )

            # Cholesterol & Creatinine on wellness / baseline visits
            if enc_i == 0 or has_hyperlipidemia or has_ckd:
                chol = (
                    round(rng.uniform(210.0, 285.0), 1)
                    if has_hyperlipidemia
                    else round(rng.uniform(145.0, 198.0), 1)
                )
                creat = (
                    round(rng.uniform(1.5, 3.1), 2)
                    if has_ckd
                    else round(rng.uniform(0.65, 1.18), 2)
                )
                observations_rows.append(
                    _build_observation(
                        obs_dt, patient_id, encounter_id, LOINC_CHOL, f"{chol:.1f}"
                    )
                )
                observations_rows.append(
                    _build_observation(
                        obs_dt, patient_id, encounter_id, LOINC_CREAT, f"{creat:.2f}"
                    )
                )

            # Smoking status recorded at initial visit
            if enc_i == 0:
                observations_rows.append(
                    _build_observation(
                        obs_dt, patient_id, encounter_id, LOINC_SMOKING, smoking_status
                    )
                )

        patients_rows.append(
            {
                "Id": patient_id,
                "BIRTHDATE": _fmt_date(birthdate),
                "DEATHDATE": _fmt_date(deathdate) if deathdate else "",
                "SSN": ssn,
                "DRIVERS": drivers,
                "PASSPORT": passport,
                "PREFIX": prefix,
                "FIRST": first_name,
                "MIDDLE": middle_name,
                "LAST": last_name,
                "SUFFIX": "",
                "MAIDEN": maiden,
                "MARITAL": marital,
                "RACE": race,
                "ETHNICITY": ethnicity,
                "GENDER": gender,
                "BIRTHPLACE": f"{loc.city}  {loc.state}  US",
                "ADDRESS": f"{rng.randint(10, 999)} {rng.choice(STREETS)}",
                "CITY": loc.city,
                "STATE": loc.state,
                "COUNTY": loc.county,
                "FIPS": loc.fips,
                "ZIP": loc.zip_code,
                "LAT": f"{lat:.6f}",
                "LON": f"{lon:.6f}",
                "HEALTHCARE_EXPENSES": f"{total_expenses:.2f}",
                "HEALTHCARE_COVERAGE": f"{total_coverage:.2f}",
                "INCOME": str(income),
            }
        )

    # -------------------------------------------------------------------------
    # Intentional clinical data-quality errors (2 records) for DQ testing
    # -------------------------------------------------------------------------
    # Error 1: Encounter occurring 2 years BEFORE the patient's BIRTHDATE
    err1_patient_id = patients_rows[0]["Id"]
    err1_birthdate = patient_birthdates[err1_patient_id]
    err1_enc_id = _rand_uuid(rng)
    err1_start = datetime.combine(
        err1_birthdate - timedelta(days=730), time(10, 0), tzinfo=timezone.utc
    )
    err1_stop = err1_start + timedelta(minutes=30)
    encounters_rows.append(
        {
            "Id": err1_enc_id,
            "START": _fmt_iso(err1_start),
            "STOP": _fmt_iso(err1_stop),
            "PATIENT": err1_patient_id,
            "ORGANIZATION": organizations[0],
            "PROVIDER": providers[0],
            "PAYER": payers[0],
            "ENCOUNTERCLASS": ENC_CHECKUP[0],
            "CODE": ENC_CHECKUP[1],
            "DESCRIPTION": ENC_CHECKUP[2],
            "BASE_ENCOUNTER_COST": "125.00",
            "TOTAL_CLAIM_COST": "185.00",
            "PAYER_COVERAGE": "140.00",
            "REASONCODE": "",
            "REASONDESCRIPTION": "",
        }
    )

    # Error 2: Physiologically impossible HbA1c observation (99.0%)
    err2_patient_id = patients_rows[1]["Id"]
    err2_enc_id, err2_enc_start = patient_first_encounter[err2_patient_id]
    err2_obs_dt = err2_enc_start + timedelta(minutes=15)
    observations_rows.append(
        _build_observation(err2_obs_dt, err2_patient_id, err2_enc_id, LOINC_HBA1C, "99.0")
    )

    # Write all 5 CSV files following official Synthea headers
    files_spec = [
        ("patients.csv", PATIENTS_HEADERS, patients_rows),
        ("encounters.csv", ENCOUNTERS_HEADERS, encounters_rows),
        ("conditions.csv", CONDITIONS_HEADERS, conditions_rows),
        ("medications.csv", MEDICATIONS_HEADERS, medications_rows),
        ("observations.csv", OBSERVATIONS_HEADERS, observations_rows),
    ]

    counts: dict[str, int] = {}
    for filename, headers, rows in files_spec:
        filepath = output_dir / filename
        with filepath.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)
        counts[filename] = len(rows)

    return {
        "counts": counts,
        "injected_errors": {
            "encounter_before_birthdate": {
                "file": "encounters.csv",
                "encounter_id": err1_enc_id,
                "patient_id": err1_patient_id,
                "patient_birthdate": _fmt_date(err1_birthdate),
                "encounter_start": _fmt_iso(err1_start),
            },
            "impossible_hba1c": {
                "file": "observations.csv",
                "patient_id": err2_patient_id,
                "encounter_id": err2_enc_id,
                "date": _fmt_iso(err2_obs_dt),
                "code": LOINC_HBA1C[1],
                "value": "99.0",
                "units": LOINC_HBA1C[3],
            },
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate realistic Synthea-compliant clinical CSV files in data/raw/."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/raw"),
        help="Target directory for generated CSV files (default: data/raw).",
    )
    parser.add_argument(
        "--n-patients",
        type=int,
        default=100,
        help="Number of synthetic patients to generate (default: 100).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for deterministic generation (default: 42).",
    )
    args = parser.parse_args()

    result = generate_synthea_dataset(
        output_dir=args.output_dir,
        n_patients=args.n_patients,
        seed=args.seed,
    )
    counts = result["counts"]
    errors = result["injected_errors"]

    print(f"Generated Synthea sample dataset in {args.output_dir.resolve()}:")
    for fname, row_count in counts.items():  # type: ignore[union-attr]
        print(f"  - {fname}: {row_count:,} rows")

    print("\nInjected intentional clinical quality errors (2):")
    e1 = errors["encounter_before_birthdate"]  # type: ignore[index]
    print(
        f"  1) Encounter before BIRTHDATE -> encounter={e1['encounter_id']} "
        f"patient={e1['patient_id']} (BIRTHDATE={e1['patient_birthdate']}, "
        f"START={e1['encounter_start']})"
    )
    e2 = errors["impossible_hba1c"]  # type: ignore[index]
    print(
        f"  2) Impossible HbA1c -> patient={e2['patient_id']} "
        f"encounter={e2['encounter_id']} (LOINC {e2['code']} = {e2['value']}{e2['units']})"
    )


if __name__ == "__main__":
    main()
