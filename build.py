"""Rebuild the SQLite warehouse in one transaction."""
from reconcile import verify
import csv
import sqlite3
import sys
from pathlib import Path

COLUMNS = "encounter_id patient_nbr age number_inpatient time_in_hospital readmitted".split()


def build(db, stream):
    start = stream.tell()
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("DROP TABLE IF EXISTS temp.staging")
    db.execute("CREATE TEMP TABLE staging(encounter_id TEXT PRIMARY KEY NOT NULL CHECK(trim(encounter_id)<>''), patient_nbr, age, number_inpatient, time_in_hospital, readmitted)")
    rows = csv.DictReader(stream)
    with db:
        db.executemany("INSERT INTO staging VALUES(?,?,?,?,?,?)",
                       ([r[k] for k in COLUMNS] for r in rows))
    count = db.execute("SELECT COUNT(*) FROM staging").fetchone()[0]
    if not count:
        raise ValueError("Empty source")
    with db:
        db.executescript(Path(__file__).with_name("warehouse.sql").read_text())
        stream.seek(start)
        verify(db, stream)
        loaded = db.execute("SELECT SUM(encounters) FROM utilization").fetchone()[0]
        if loaded != count:
            raise ValueError("Counts do not reconcile")


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as source:
        conn = sqlite3.connect("hospital.db")
        build(conn, source)
        cursor = conn.execute("SELECT * FROM utilization ORDER BY age_band, prior")
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow([col[0] for col in cursor.description])
        writer.writerows(cursor)
        conn.close()
