"""Cluster bootstrap for a exploratory descriptive contrast."""
import json
import sqlite3
import random


def contrast(db, repeats=500):
    rows = db.execute("""SELECT patient_id, SUM(prior_stays=0), SUM(early*(prior_stays=0)),
        SUM(prior_stays>=2), SUM(early*(prior_stays>=2))
        FROM encounter JOIN age_band USING(age_key)
        WHERE label='[60-70)' AND prior_stays<>1 GROUP BY patient_id ORDER BY patient_id""").fetchall()
    def gap(sample):
        a, b, c, d = map(sum, zip(*(row[1:] for row in sample)))
        return 100*(d/c-b/a) if a and c else None
    rng = random.Random(42)
    values = sorted(v for _ in range(repeats)
                    if (v := gap(rng.choices(rows, k=len(rows)))) is not None)
    if not values:
        raise ValueError("Both cohorts required")
    return dict(points=gap(rows), lower=values[int(.025*len(values))],
                upper=values[int(.975*len(values))], valid_draws=len(values))


if __name__ == "__main__":
    with sqlite3.connect("file:hospital.db?mode=ro", uri=True) as db:
        print(json.dumps(contrast(db), indent=2))
