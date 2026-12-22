"""Rebuild the SQLite warehouse in one transaction."""
import csv
import sqlite3
import sys
from pathlib import Path

from quality import check
from reconcile import verify

COLUMNS = ("encounter_id patient_nbr age number_inpatient time_in_hospital readmitted "
           "discharge_disposition_id admission_type_id admission_source_id diag_1 gender race").split()


def build(db, stream):
    """Load a seekable CSV. Returns the quality results. Old data survives any failure."""
    start = stream.tell()
    db.execute("DROP TABLE IF EXISTS temp.staging")
    extra = ", ".join(COLUMNS[1:])
    db.execute("CREATE TEMP TABLE staging(encounter_id TEXT PRIMARY KEY NOT NULL "
               f"CHECK(trim(encounter_id)<>''), {extra})")
    rows = csv.DictReader(stream)
    missing = set(COLUMNS) - set(rows.fieldnames or [])
    if missing:
        raise ValueError(f"Source is missing columns: {sorted(missing)}")
    with db:
        db.executemany(f"INSERT INTO staging VALUES({','.join('?' * len(COLUMNS))})",
                       ([r[k] for k in COLUMNS] for r in rows))
    if not db.execute("SELECT COUNT(*) FROM staging").fetchone()[0]:
        raise ValueError("Empty source")
    db.execute("PRAGMA foreign_keys=OFF")  # checked explicitly before commit
    with db:
        db.executescript(Path(__file__).with_name("warehouse.sql").read_text())
        results = check(db)
        db.executemany("INSERT INTO quality_result VALUES(:rule,:severity,:rows)", results)
        stream.seek(start)
        verify(db, stream)
    db.execute("PRAGMA foreign_keys=ON")
    return results


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as source:
        conn = sqlite3.connect("hospital.db")
        results = build(conn, source)
        cursor = conn.execute("SELECT * FROM utilization ORDER BY age_band, prior")
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow([col[0] for col in cursor.description])
        writer.writerows(cursor)
        conn.close()
    for r in results:
        print(f"{r['severity']:7} {r['rows']:>7,}  {r['rule']}", file=sys.stderr)
