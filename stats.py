"""Wilson score interval. It treats encounters as independent, so it is too narrow
where patients repeat; the headline contrast uses a patient bootstrap instead."""
from math import sqrt

MIN_CELL = 30


def wilson(successes, n, z=1.96):
    if n <= 0 or not 0 <= successes <= n:
        raise ValueError("Need 0 <= successes <= n and n > 0")
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)
