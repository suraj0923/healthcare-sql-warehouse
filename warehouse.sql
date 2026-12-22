BEGIN;
DROP VIEW IF EXISTS utilization;
DROP VIEW IF EXISTS cohort_comparison;
DROP VIEW IF EXISTS segment_returns;
DROP VIEW IF EXISTS adjusted_returns;
DROP VIEW IF EXISTS patient_frequency;
DROP VIEW IF EXISTS diagnosis_concentration;
DROP VIEW IF EXISTS eligible;
DROP TABLE IF EXISTS quality_result;
DROP TABLE IF EXISTS encounter;
DROP TABLE IF EXISTS age_band;
DROP TABLE IF EXISTS dim_diagnosis;
DROP TABLE IF EXISTS dim_discharge;
DROP TABLE IF EXISTS dim_admission_type;
DROP TABLE IF EXISTS dim_admission_source;

CREATE TABLE quality_result (rule TEXT PRIMARY KEY, severity TEXT NOT NULL, rows INTEGER NOT NULL) STRICT;

-- Dimensions. Code meanings follow the UCI ID mapping, grouped for reporting.
CREATE TABLE age_band (
    age_key INTEGER PRIMARY KEY,
    label TEXT UNIQUE NOT NULL
);
INSERT INTO age_band(label) SELECT DISTINCT age FROM staging ORDER BY age;

CREATE TABLE dim_discharge (
    discharge_key INTEGER PRIMARY KEY,
    grp TEXT NOT NULL,
    eligible INTEGER NOT NULL CHECK(eligible IN (0,1))
) STRICT;
WITH RECURSIVE ids(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM ids WHERE i < 30)
INSERT INTO dim_discharge
SELECT i,
       CASE WHEN i = 1 THEN 'Home'
            WHEN i IN (6,8) THEN 'Home with care'
            WHEN i IN (3,4,24) THEN 'Nursing facility'
            WHEN i IN (2,5,9,10,15,22,23,27,28,29,30) THEN 'Hospital or rehab transfer'
            WHEN i = 7 THEN 'Left against advice'
            WHEN i IN (11,19,20,21) THEN 'Expired'
            WHEN i IN (13,14) THEN 'Hospice'
            WHEN i IN (18,25,26) THEN 'Unknown'
            ELSE 'Other' END,
       i NOT IN (11,13,14,19,20,21)
FROM ids;

CREATE TABLE dim_admission_type (admission_type_key INTEGER PRIMARY KEY, label TEXT NOT NULL) STRICT;
INSERT INTO dim_admission_type VALUES
    (1,'Emergency'),(2,'Urgent'),(3,'Elective'),(4,'Newborn'),
    (5,'Unknown'),(6,'Unknown'),(7,'Trauma center'),(8,'Unknown');

CREATE TABLE dim_admission_source (admission_source_key INTEGER PRIMARY KEY, label TEXT NOT NULL) STRICT;
WITH RECURSIVE ids(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM ids WHERE i < 26)
INSERT INTO dim_admission_source
SELECT i, CASE WHEN i = 7 THEN 'Emergency room'
               WHEN i IN (1,2,3) THEN 'Referral'
               WHEN i IN (4,5,6,10,18,22,25,26) THEN 'Transfer'
               ELSE 'Other or unknown' END
FROM ids;

-- Primary diagnosis, ICD-9 chapters as grouped by Strack et al. (2014).
CREATE TABLE dim_diagnosis (diagnosis_key TEXT PRIMARY KEY, grp TEXT NOT NULL) STRICT;
INSERT INTO dim_diagnosis
WITH codes AS (
    SELECT DISTINCT diag_1 AS code, CAST(diag_1 AS INTEGER) AS n FROM staging
)
SELECT code,
       CASE WHEN code IN ('?','') THEN 'Missing'
            WHEN substr(code,1,1) IN ('V','E') THEN 'Other'
            WHEN n = 250 THEN 'Diabetes'
            WHEN n BETWEEN 390 AND 459 OR n = 785 THEN 'Circulatory'
            WHEN n BETWEEN 460 AND 519 OR n = 786 THEN 'Respiratory'
            WHEN n BETWEEN 520 AND 579 OR n = 787 THEN 'Digestive'
            WHEN n BETWEEN 580 AND 629 OR n = 788 THEN 'Genitourinary'
            WHEN n BETWEEN 800 AND 999 THEN 'Injury'
            WHEN n BETWEEN 710 AND 739 THEN 'Musculoskeletal'
            WHEN n BETWEEN 140 AND 239 THEN 'Neoplasm'
            ELSE 'Other' END
FROM codes;

-- Fact: one row per encounter.
CREATE TABLE encounter (
    encounter_id INTEGER PRIMARY KEY,
    patient_id INTEGER NOT NULL,
    age_key INTEGER NOT NULL REFERENCES age_band,
    discharge_key INTEGER NOT NULL REFERENCES dim_discharge,
    admission_type_key INTEGER NOT NULL REFERENCES dim_admission_type,
    admission_source_key INTEGER NOT NULL REFERENCES dim_admission_source,
    diagnosis_key TEXT NOT NULL REFERENCES dim_diagnosis,
    prior_stays INTEGER NOT NULL CHECK(prior_stays >= 0),
    days INTEGER NOT NULL CHECK(days BETWEEN 1 AND 14),
    early INTEGER NOT NULL CHECK(early IN (0,1))
) STRICT;

INSERT INTO encounter
SELECT encounter_id, patient_nbr, age_key, discharge_disposition_id, admission_type_id,
       admission_source_id, diag_1, number_inpatient, time_in_hospital,
       CASE readmitted WHEN '<30' THEN 1 WHEN '>30' THEN 0 WHEN 'NO' THEN 0 END
FROM staging JOIN age_band ON age = label;

CREATE INDEX age_utilization ON encounter(age_key, prior_stays);
CREATE INDEX patient_lookup ON encounter(patient_id);

-- Encounters where a later readmission was possible and intended to be avoided.
CREATE VIEW eligible AS
SELECT e.*, a.label AS age_band, d.grp AS discharge, t.label AS admission_type,
       s.label AS admission_source, x.grp AS diagnosis
FROM encounter e
JOIN age_band a USING (age_key)
JOIN dim_discharge d USING (discharge_key)
JOIN dim_admission_type t USING (admission_type_key)
JOIN dim_admission_source s USING (admission_source_key)
JOIN dim_diagnosis x USING (diagnosis_key)
WHERE d.eligible = 1;

CREATE VIEW utilization AS
WITH cohorts AS (
    SELECT age_band, CASE WHEN prior_stays >= 2 THEN '2+' ELSE CAST(prior_stays AS TEXT) END AS prior,
           patient_id, days, early
    FROM eligible
), summary AS (
    SELECT age_band, prior, COUNT(*) AS encounters,
           COUNT(DISTINCT patient_id) AS patients,
           SUM(early) AS returns, ROUND(AVG(days),2) AS mean_days
    FROM cohorts GROUP BY age_band, prior
)
SELECT *, ROUND(100.0 * returns / encounters,2) AS return_pct,
       ROUND(100.0 * SUM(returns) OVER (PARTITION BY age_band) /
                     SUM(encounters) OVER (PARTITION BY age_band),2) AS age_pct
FROM summary;

CREATE VIEW cohort_comparison AS
WITH base AS (
    SELECT CASE WHEN prior_stays >= 2 THEN '2+' ELSE CAST(prior_stays AS TEXT) END AS prior,
           early, d.eligible
    FROM encounter JOIN dim_discharge d USING (discharge_key)
)
SELECT prior, COUNT(*) AS all_encounters,
       ROUND(100.0 * AVG(early),2) AS all_return_pct,
       SUM(eligible) AS eligible_encounters,
       ROUND(100.0 * SUM(early * eligible) / SUM(eligible),2) AS eligible_return_pct
FROM base GROUP BY prior;

CREATE VIEW segment_returns AS
SELECT 'Primary diagnosis' AS dimension, diagnosis AS segment, COUNT(*) AS encounters, SUM(early) AS returns
FROM eligible GROUP BY diagnosis
UNION ALL SELECT 'Discharge destination', discharge, COUNT(*), SUM(early) FROM eligible GROUP BY discharge
UNION ALL SELECT 'Admission type', admission_type, COUNT(*), SUM(early) FROM eligible GROUP BY admission_type
UNION ALL SELECT 'Admission source', admission_source, COUNT(*), SUM(early) FROM eligible GROUP BY admission_source;

-- Direct age standardization: each destination's age-specific rates, weighted by the
-- age mix of all eligible encounters. Cells under 30 are dropped and weights rescaled.
CREATE VIEW adjusted_returns AS
WITH standard AS (
    SELECT age_key, 1.0 * COUNT(*) / SUM(COUNT(*)) OVER () AS weight
    FROM eligible GROUP BY age_key
), cells AS (
    SELECT discharge, age_key, COUNT(*) AS n, 1.0 * SUM(early) / COUNT(*) AS rate
    FROM eligible GROUP BY discharge, age_key HAVING COUNT(*) >= 30
), totals AS (
    SELECT discharge, COUNT(*) AS encounters, 1.0 * SUM(early) / COUNT(*) AS crude
    FROM eligible GROUP BY discharge HAVING COUNT(*) >= 500
)
SELECT discharge, encounters, ROUND(100 * crude,2) AS crude_pct,
       ROUND(100 * SUM(rate * weight) / SUM(weight),2) AS age_adjusted_pct,
       ROUND(100 * SUM(weight),1) AS age_weight_covered_pct
FROM totals JOIN cells USING (discharge) JOIN standard USING (age_key)
GROUP BY discharge;

CREATE VIEW patient_frequency AS
WITH per_patient AS (
    SELECT patient_id, COUNT(*) AS n, SUM(early) AS returns FROM eligible GROUP BY patient_id
), banded AS (
    SELECT CASE WHEN n >= 4 THEN '4+' ELSE CAST(n AS TEXT) END AS encounters_per_patient, n, returns
    FROM per_patient
), grouped AS (
    SELECT encounters_per_patient, COUNT(*) AS patients, SUM(n) AS encounters, SUM(returns) AS returns
    FROM banded GROUP BY encounters_per_patient
)
SELECT *, ROUND(100.0 * patients / SUM(patients) OVER (),2) AS patient_share_pct,
       ROUND(100.0 * returns / SUM(returns) OVER (),2) AS return_share_pct
FROM grouped;

CREATE VIEW diagnosis_concentration AS
WITH totals AS (
    SELECT diagnosis, SUM(early) AS returns FROM eligible GROUP BY diagnosis
)
SELECT RANK() OVER (ORDER BY returns DESC) AS position, diagnosis, returns,
       ROUND(100.0 * SUM(returns) OVER (ORDER BY returns DESC, diagnosis) /
             SUM(returns) OVER (),2) AS cumulative_return_pct
FROM totals;
