BEGIN;
DROP VIEW IF EXISTS utilization;
DROP TABLE IF EXISTS encounter;
DROP TABLE IF EXISTS age_band;

CREATE TABLE age_band (
    age_key INTEGER PRIMARY KEY,
    label TEXT UNIQUE NOT NULL
);
INSERT INTO age_band(label) SELECT DISTINCT age FROM staging ORDER BY age;

CREATE TABLE encounter (
    encounter_id INTEGER PRIMARY KEY,
    patient_id INTEGER NOT NULL,
    age_key INTEGER NOT NULL REFERENCES age_band,
    prior_stays INTEGER NOT NULL CHECK(prior_stays >= 0),
    days INTEGER NOT NULL CHECK(days BETWEEN 1 AND 14),
    early INTEGER NOT NULL CHECK(early IN (0,1))
) STRICT;

INSERT INTO encounter
SELECT encounter_id, patient_nbr, age_key, number_inpatient, time_in_hospital,
       CASE readmitted WHEN '<30' THEN 1 WHEN '>30' THEN 0 WHEN 'NO' THEN 0 END
FROM staging JOIN age_band ON age = label;

CREATE INDEX age_utilization ON encounter(age_key, prior_stays);
CREATE VIEW utilization AS
WITH cohorts AS (
    SELECT label AS age_band,
           CASE WHEN prior_stays >= 2 THEN '2+' ELSE CAST(prior_stays AS TEXT) END AS prior,
           patient_id, days, early
    FROM encounter JOIN age_band USING (age_key)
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
