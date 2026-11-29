"""Deterministic synthetic observations for tests (plain stdlib only)."""
import math
import random

CENTERS = (
    (2.1, 0.12, -177.0),
    (5.8, 0.23, 64.0),
    (8.2, 0.39, -58.0),
)


def make_rows(prefix="p", count=60, seed=7, jitter=0.08, extra=()):
    rng = random.Random(seed)
    rows = []
    for i in range(count):
        rms, side, phase = CENTERS[i % 3]
        rows.append({
            "id": f"{prefix}-{i + 1:03d}",
            "rms_mm_s": round(max(0.0, min(24.0, rms + rng.normalvariate(0, jitter))), 4),
            "sideband_ratio": round(max(0.0, min(1.0, side + rng.normalvariate(0, jitter * 0.2))), 5),
            "phase_deg": round((phase + rng.normalvariate(0, 2.5) + 180) % 360 - 180, 3),
        })
    for point in extra:
        rows.append(point)
    return rows


def shifted_copy(rows, prefix, phase_shift=0.0):
    """Same measured-point ids, slightly different readings (re-measurement)."""
    copied = []
    for row in rows:
        phase = (row["phase_deg"] + phase_shift + 180) % 360 - 180
        copied.append({
            "id": row["id"],
            "rms_mm_s": round(row["rms_mm_s"] * 1.01, 4),
            "sideband_ratio": row["sideband_ratio"],
            "phase_deg": round(phase, 3),
        })
    return copied


def new_points(prefix, start, count):
    rng = random.Random(13)
    rows = []
    for i in range(count):
        rms, side, phase = CENTERS[i % 3]
        rows.append({
            "id": f"{prefix}-{start + i:03d}",
            "rms_mm_s": round(rms + rng.normalvariate(0, 0.08), 4),
            "sideband_ratio": round(side, 5),
            "phase_deg": round((phase + rng.normalvariate(0, 2.5) + 180) % 360 - 180, 3),
        })
    return rows


def assert_close(value, expected, tolerance=1e-9):
    assert math.isfinite(value) and abs(value - expected) <= tolerance
