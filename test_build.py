import io
import sqlite3
import unittest

from build import build, COLUMNS
from quality import QualityError


def source(*rows):
    """Each row overrides a fictional default encounter."""
    base = dict(patient_nbr="7", age="A", number_inpatient="0", time_in_hospital="3",
                readmitted="NO", discharge_disposition_id="1", admission_type_id="1",
                admission_source_id="7", diag_1="428", gender="Female", race="Other")
    lines = [",".join(COLUMNS)]
    for i, row in enumerate(rows, 1):
        values = dict(base, encounter_id=str(i), **row)
        lines.append(",".join(values[c] for c in COLUMNS))
    return io.StringIO("\n".join(lines) + "\n")


TWO = ({}, dict(number_inpatient="3", time_in_hospital="2", readmitted="<30"))


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        build(self.db, source(*TWO))

    def count(self, table="encounter"):
        return self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_refresh(self):
        build(self.db, source(*TWO))
        rows = self.db.execute("SELECT prior,return_pct,age_pct FROM utilization ORDER BY prior")
        self.assertEqual(rows.fetchall(), [("0",0,50), ("2+",100,50)])

    def test_deaths_and_hospice_are_kept_in_fact_but_not_in_rates(self):
        build(self.db, source(*TWO, dict(discharge_disposition_id="11"),
                              dict(discharge_disposition_id="13")))
        self.assertEqual((self.count(), self.count("eligible")), (4, 2))

    def test_failed_refresh_retains_previous_data(self):
        for bad, error in ((dict(readmitted="?"), sqlite3.IntegrityError),
                           (dict(discharge_disposition_id="99"), (QualityError, ValueError)),
                           (dict(time_in_hospital="40"), sqlite3.IntegrityError)):
            with self.assertRaises(error):
                build(self.db, source(bad))
            self.assertEqual(self.count(), 2)

    def test_missing_column(self):
        with self.assertRaises(ValueError):
            build(self.db, io.StringIO("encounter_id\n1\n"))

    def test_diagnosis_groups(self):
        codes = {"250.83": "Diabetes", "428": "Circulatory", "786": "Respiratory",
                 "V58": "Other", "?": "Missing", "820": "Injury"}
        build(self.db, source(*(dict(diag_1=c) for c in codes)))
        self.assertEqual(dict(self.db.execute("SELECT diagnosis_key,grp FROM dim_diagnosis")), codes)

    def test_contrast(self):
        from compare import contrast
        build(self.db, source(*(dict(r, age="[60-70)") for r in TWO)))
        self.assertEqual(contrast(self.db, 10)["points"], 100)

    def test_same_count_wrong_cohort(self):
        from reconcile import verify
        self.db.execute("UPDATE encounter SET early=1-early")
        with self.assertRaises(ValueError):
            verify(self.db, source(*TWO))

    def test_age_adjustment_removes_age_mix(self):
        # Equal age-specific rates at two destinations but opposite age mixes.
        rows = []
        for dest, young, old in (("1", 900, 100), ("3", 100, 900)):
            for age, n, rate in (("A", young, .1), ("B", old, .3)):
                rows += [dict(age=age, discharge_disposition_id=dest,
                              readmitted="<30" if i < n * rate else "NO") for i in range(n)]
        build(self.db, source(*rows))
        got = self.db.execute("SELECT crude_pct,age_adjusted_pct FROM adjusted_returns "
                              "ORDER BY discharge").fetchall()
        self.assertEqual([r[1] for r in got], [20.0, 20.0])
        self.assertEqual(sorted(r[0] for r in got), [12.0, 28.0])

    def test_report_suppresses_small_groups_and_renders(self):
        from report import collect, markdown, page
        build(self.db, source(*(dict(r, age="[60-70)") for r in TWO for _ in range(40)),
                              dict(age="[60-70)", number_inpatient="1")))
        data = collect(self.db)
        self.assertEqual(data["suppressed_cells"], 1)
        self.assertNotIn("1", [r["prior"] for r in data["utilization"]])
        self.assertIn("Warehouse analysis", markdown(data))
        self.assertNotIn("__DATA__", page(data))


class StatsTests(unittest.TestCase):
    def test_wilson(self):
        from stats import wilson
        low, high = wilson(0, 10)
        self.assertEqual(low, 0.0)
        self.assertTrue(0.25 < high < 0.30)
        with self.assertRaises(ValueError):
            wilson(2, 1)
