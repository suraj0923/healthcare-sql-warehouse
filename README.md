# Hospital utilization by age and prior admissions

[Interactive results](https://suraj0923.github.io/healthcare-sql-warehouse/) · [Dashboard source](docs/index.html)

```mermaid
flowchart TD
    CSV --> Staging --> Facts --> Cohorts --> Export
```

Among encounters for people aged 60–69, how often did an early return follow discharge?

| Prior inpatient stays | Encounters | Early returns | Rate |
|---|---:|---:|---:|
| 0 | 15,057 | 1,274 | 8.46% |
| 1 | 4,278 | 565 | 13.21% |
| 2+ | 3,148 | 663 | 21.06% |

The gap between the first and last groups was 12.60 percentage points. These are descriptive rates. Differences in illness severity and repeated encounters may affect the comparison.

## Build locally

Extract diabetic_data.csv from [UCI Diabetes 130-US Hospitals](https://doi.org/10.24432/C5230J). Use Python 3.11+ with SQLite 3.37+.

```sh
python3 -m unittest
python3 build.py /path/to/diabetic_data.csv > summary.csv
```

The loader stages six fields, rebuilds hospital.db in a transaction and verifies that the summary covers every source row before committing. Keep the database local. The [aggregate export](summary.csv) contains no patient keys.

## Query the warehouse

The encounter fact table stores one row per encounter. An age dimension supplies the band labels. The utilization view groups prior inpatient visits into zero, one and two or more. A window calculation divides age-level returns by age-level encounters to avoid averaging subgroup percentages.

```sql
SELECT age_band, prior, encounters, return_pct, age_pct
FROM utilization
WHERE encounters >= 1000
ORDER BY return_pct DESC;
```

Return means the source label <30. The denominator includes every encounter in the group. Patients may occur in more than one group, so distinct patient counts cannot be added across groups. Mean days measures length of stay.

## Verification and container

Run `python3 -m unittest` in the project environment. Build the aggregate dashboard with `docker build -t portfolio-demo .` and start it with `docker run --rm -p 127.0.0.1:8080:8080 portfolio-demo`. Open http://localhost:8080. The image serves only the saved dashboard. Rerunning the analysis does not update the static snapshot.
