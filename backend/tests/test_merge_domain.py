import pytest

from src.domain import merge as merge_domain


def _batch(id_, name, rows):
    return {"id": id_, "name": name, "rows": rows}


def test_combine_deduplicates_by_point_id_latest_wins():
    shared = [{"id": f"p-{i:03d}", "rms_mm_s": float(i),
               "sideband_ratio": 0.1, "phase_deg": 10.0} for i in range(1, 41)]
    first = _batch("11111111-1111-1111-1111-111111111111", "a.csv", shared)
    second_rows = [dict(shared[1], rms_mm_s=9.0)] + [
        {"id": f"q-{i:03d}", "rms_mm_s": 3.0, "sideband_ratio": 0.3, "phase_deg": 30.0}
        for i in range(1, 6)
    ]
    second = _batch("22222222-2222-2222-2222-222222222222", "b.csv", second_rows)
    rows, lineage = merge_domain.combine([first, second])
    assert len(rows) == 45
    by_id = {row["id"]: row for row in rows}
    assert by_id["p-002"]["rms_mm_s"] == 9.0  # later batch overwrites
    assert lineage["duplicate_points"] == 1
    assert [source["name"] for source in lineage["sources"]] == ["a.csv", "b.csv"]


def test_combine_requires_two_batches():
    with pytest.raises(ValueError, match="at least two"):
        merge_domain.combine([_batch("11111111-1111-1111-1111-111111111111", "a.csv", [])])


def test_combine_enforces_minimum_distinct_points():
    rows = [{"id": f"p-{i:03d}", "rms_mm_s": 1.0, "sideband_ratio": 0.1, "phase_deg": 1.0}
            for i in range(10)]
    first = _batch("11111111-1111-1111-1111-111111111111", "a.csv", rows)
    second = _batch("22222222-2222-2222-2222-222222222222", "b.csv", rows)
    with pytest.raises(ValueError, match="distinct measured points"):
        merge_domain.combine([first, second])
