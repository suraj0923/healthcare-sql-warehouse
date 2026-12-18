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

Run `python3 -m unittest` in the project environment. Build the aggregate dashboard with `docker build -t portfolio-demo .` and start it with `docker run --rm -p 127.0.0.1:8080:8080 portfolio-demo`. Open http://localhost:8080. The image serves a browser application and aggregate snapshots. Regenerating analysis files does not automatically refresh the embedded data.

## Does the difference persist across resampled patients?

After building hospital.db, run `python3 compare.py`. Resampling whole patients 500 times gives a 95% percentile interval of 10.74–14.27 percentage points around the 12.60-point age 60–69 contrast. This exploratory contrast excludes zero under this resampling scheme. The groups are unadjusted and the analysis cannot establish a causal effect.

## Power BI report recipe

Import summary.csv as Utilization. Set prior and age_band to text and encounters and returns to whole numbers. Add [measures.dax](measures.dax) one measure at a time. Format Return Rate and Age Benchmark as percentages. Use age_band on matrix rows and prior on columns, with Return Rate and Gap in Points as values. Add two cards for Encounters and Early Returns. With no filters expect 101,766 and 11,357. Never sum the patients column across cells. This is a report specification, not a PBIX file.

## Reconciliation before commit

The loader independently rereads a seekable CSV and compares encounters, early returns and bed days by age and utilization bucket. A mismatch aborts the transaction even when overall row counts match. The test suite swaps two outcome labels to demonstrate this failure.
