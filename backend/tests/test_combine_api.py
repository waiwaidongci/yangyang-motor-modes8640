from tests.helpers import make_rows, new_points, shifted_copy
from tests.workflow import create_batch, run_until_done


def test_combine_deduplicates_measured_points_and_records_lineage(client, auth):
    analyst = auth(client, "analyst")
    reader = auth(client, "reader")

    rows_a = make_rows("p", 60, seed=3)
    rows_b = shifted_copy(rows_a, "p") + new_points("q", 1, 6)
    id_a = create_batch(client, analyst, "shift-a.csv", rows_a)
    id_b = create_batch(client, analyst, "shift-b.csv", rows_b)

    response = client.post("/api/motor-sweeps/combine", headers=analyst, json={
        "name": "combined-shift.csv", "dataset_ids": [str(id_a), str(id_b)],
    })
    assert response.status_code == 201, response.text
    merged = response.json()
    assert merged["duplicate_points"] == 60
    assert merged["row_count"] == 66
    assert merged["source_count"] == 2
    assert {source["name"] for source in merged["sources"]} == {"shift-a.csv", "shift-b.csv"}

    composition = client.get(f"/api/motor-sweeps/{merged['id']}/composition", headers=reader)
    assert composition.status_code == 200
    assert composition.json()["duplicate_points"] == 60

    # Repeated point ids kept the later batch's re-measured reading.
    detail = client.get(f"/api/motor-sweeps/{merged['id']}", headers=reader).json()
    first = {row["id"]: row for row in detail["preview"]}
    expected = {row["id"]: row for row in rows_b}
    for point_id, row in first.items():
        assert row["rms_mm_s"] == expected[point_id]["rms_mm_s"]


def test_combine_rejects_unknown_batch_and_single_batch(client, auth):
    analyst = auth(client, "analyst")
    missing = client.post("/api/motor-sweeps/combine", headers=analyst, json={
        "name": "bad-combine.csv",
        "dataset_ids": ["33333333-3333-3333-3333-333333333333",
                        "44444444-4444-4444-4444-444444444444"],
    })
    assert missing.status_code == 404

    rows = make_rows("p", 60, seed=5)
    only = create_batch(client, analyst, "only.csv", rows)
    one = client.post("/api/motor-sweeps/combine", headers=analyst, json={
        "name": "one-combine.csv", "dataset_ids": [str(only)],
    })
    assert one.status_code == 422


def test_run_on_combined_batch_uses_combined_scale(client, auth):
    analyst = auth(client, "analyst")
    rows_a = make_rows("p", 60, seed=9)
    rows_b = new_points("q", 1, 36)
    id_a = create_batch(client, analyst, "scale-a.csv", rows_a)
    id_b = create_batch(client, analyst, "scale-b.csv", rows_b)
    merged = client.post("/api/motor-sweeps/combine", headers=analyst, json={
        "name": "scale-combined.csv", "dataset_ids": [str(id_a), str(id_b)],
    }).json()["id"]

    response = client.post("/api/runs", headers={**analyst, "Idempotency-Key": "combined-run"},
                           json={"dataset_id": str(merged)})
    assert response.status_code == 202
    run_id = response.json()["id"]
    run_until_done(run_id)
    report = client.get(f"/api/runs/{run_id}", headers=analyst).json()["report"]
    assert report["observations"] == 96
    assert report["metrics"]["cluster_count"] >= 1
    assert report["metrics"]["noise_fraction"] <= 0.22
