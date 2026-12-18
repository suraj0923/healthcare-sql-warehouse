import io
import sqlite3
import unittest
from build import build, COLUMNS


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.csv = ",".join(COLUMNS)+"\n1,7,A,0,3,NO\n2,7,A,3,2,<30\n"
        build(self.db, io.StringIO(self.csv))

    def test_refresh(self):
        build(self.db, io.StringIO(self.csv))
        rows = self.db.execute("SELECT prior,return_pct,age_pct FROM utilization ORDER BY prior")
        self.assertEqual(rows.fetchall(), [("0",0,50), ("2+",100,50)])

    def test_failed_refresh_retains_previous_data(self):
        with self.assertRaises(sqlite3.IntegrityError):
            build(self.db, io.StringIO(self.csv.replace("NO","?")))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM encounter").fetchone()[0],2)

    def test_contrast(self):
        from compare import contrast
        build(self.db, io.StringIO(self.csv.replace(",A,", ",[60-70),")))
        self.assertEqual(contrast(self.db, 10)["points"], 100)

    def test_same_count_wrong_cohort(self):
        from reconcile import verify
        self.db.execute("UPDATE encounter SET early=1-early")
        with self.assertRaises(ValueError):
            verify(self.db, io.StringIO(self.csv))
