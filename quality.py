"""Data quality rules. An error rolls back the whole refresh; a warning is reported."""

# name, severity, SQL that counts violating rows
RULES = [
    ("unknown outcome label", "error",
     "SELECT COUNT(*) FROM staging WHERE readmitted IS NULL OR readmitted NOT IN ('<30','>30','NO')"),
    ("missing patient key", "error",
     "SELECT COUNT(*) FROM staging WHERE trim(COALESCE(patient_nbr,'')) IN ('','?')"),
    ("rows lost loading the fact table", "error",
     "SELECT (SELECT COUNT(*) FROM staging) - (SELECT COUNT(*) FROM encounter)"),
    ("code with no dimension row", "error", "SELECT COUNT(*) FROM pragma_foreign_key_check"),
    ("missing primary diagnosis", "warning",
     "SELECT COUNT(*) FROM encounter e JOIN dim_diagnosis d USING (diagnosis_key) WHERE d.grp='Missing'"),
    ("unknown discharge destination", "warning",
     "SELECT COUNT(*) FROM encounter e JOIN dim_discharge d USING (discharge_key) WHERE d.grp='Unknown'"),
    ("unknown gender", "warning",
     "SELECT COUNT(*) FROM staging WHERE gender NOT IN ('Female','Male')"),
    ("unknown race", "warning", "SELECT COUNT(*) FROM staging WHERE race IN ('?','')"),
]


class QualityError(ValueError):
    pass


def check(db):
    results = [dict(rule=name, severity=level, rows=db.execute(sql).fetchone()[0])
               for name, level, sql in RULES]
    failed = [f"{r['rule']} ({r['rows']})" for r in results
              if r["severity"] == "error" and r["rows"]]
    if failed:
        raise QualityError("Quality checks failed: " + "; ".join(failed))
    return results
