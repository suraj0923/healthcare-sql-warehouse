"""Independent source-to-mart checks on encounters, returns and bed days."""
import csv
from collections import Counter

INELIGIBLE = {"11", "13", "14", "19", "20", "21"}  # expired or hospice


def verify(db, stream):
    expected = Counter()
    for row in csv.DictReader(stream):
        if row["discharge_disposition_id"] in INELIGIBLE:
            continue
        n = int(row["number_inpatient"])
        key = (row["age"], str(n) if n < 2 else "2+")
        expected[key,"encounters"] += 1
        expected[key,"returns"] += int(row["readmitted"] == "<30")
        expected[key,"bed_days"] += int(row["time_in_hospital"])
    actual = Counter()
    for age, group, count, returns in db.execute(
            "SELECT age_band,prior,encounters,returns FROM utilization"):
        actual[(age,group),"encounters"] = count
        actual[(age,group),"returns"] = returns
    for age, n, days in db.execute("""SELECT age_band,prior_stays,SUM(days)
        FROM eligible GROUP BY age_band,prior_stays"""):
        actual[(age,str(n) if n < 2 else "2+"),"bed_days"] += days
    if expected != actual:
        raise ValueError("Cohort totals changed during load")
