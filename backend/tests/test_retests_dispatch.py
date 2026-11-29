from tests.helpers import make_rows, new_points
from tests.workflow import approve, create_batch, dispatch, start_run


def _cluster_points(report, cluster_id):
    return [r["id"] for r in report["artifact"]["records"] if r["cluster_id"] == cluster_id]


def _cluster_of(report, point_id):
    return next(r["cluster_id"] for r in report["artifact"]["records"] if r["id"] == point_id)


def test_full_dispatch_lifecycle_transfer_pause_resume_and_readback(client, auth):
    analyst = auth(client, "analyst")
    reviewer = auth(client, "reviewer")
    reader = auth(client, "reader")

    # ---- Shift A: single registered idle batch, approved and dispatched ----
    rows_a = make_rows("p", 60, seed=21)
    batch_a = create_batch(client, analyst, "shift-a.csv", rows_a)
    run_a, body_a = start_run(client, analyst, batch_a, "run-a")
    approve(client, reviewer, run_a)
    result_a = dispatch(client, reviewer, run_a)
    assert result_a["paused"] == 0
    assert result_a["issued"] == len(result_a["blocks"])
    first_numbers = {b["cluster_id"]: b["order_no"] for b in result_a["blocks"]}
    assert all(no.startswith("JX-") for no in first_numbers.values())

    orders_a = client.get("/api/maintenance-orders",
                          headers=reader, params={"run_id": str(run_a)}).json()
    assert len(orders_a) == result_a["issued"]

    # Readback by the original number returns the evidence frozen at issue time.
    sample_no = first_numbers[0]
    readback = client.get(f"/api/maintenance-orders/by-number/{sample_no}", headers=reader).json()
    assert readback["order_no"] == sample_no
    assert readback["evidence"]["run_id"] == str(run_a)
    assert readback["evidence"]["dataset_sha256"] == body_a["report"]["dataset_sha256"]
    assert readback["evidence"]["parameters"] == body_a["parameters"]

    # ---- Shift B: combined sweep, old reps stay in the same connected block ----
    rows_b = new_points("q", 1, 36)
    batch_b = create_batch(client, analyst, "shift-b.csv", rows_b)
    combined = client.post("/api/motor-sweeps/combine", headers=analyst, json={
        "name": "shift-ab.csv", "dataset_ids": [str(batch_a), str(batch_b)],
    }).json()["id"]
    run_b, body_b = start_run(client, analyst, combined, "run-b")
    approve(client, reviewer, run_b)
    result_b = dispatch(client, reviewer, run_b)

    report_b = body_b["report"]
    transferred = [b for b in result_b["blocks"] if b["transferred_from"]]
    assert transferred, "expected at least one block to inherit an earlier order number"
    transferred_numbers = []
    for block in transferred:
        old = next(o for o in orders_a if o["order_no"] == block["order_no"])
        # The inheritance rule: the old representative now lands in this block.
        assert _cluster_of(report_b, old["representative_id"]) == block["cluster_id"]
        transferred_numbers.append(block["order_no"])
    assert set(transferred_numbers) <= set(first_numbers.values())
    # Every transferred number is unique; no number was minted twice.
    numbers = [b["order_no"] for b in result_b["blocks"] if b["order_no"]]
    assert len(numbers) == len(set(numbers))

    # ---- Shift C: concurrent retests; one 'different' pauses only that block ----
    rows_c = new_points("r", 100, 36)
    batch_c = create_batch(client, analyst, "shift-c.csv", rows_c)
    combined_c = client.post("/api/motor-sweeps/combine", headers=analyst, json={
        "name": "shift-ac.csv", "dataset_ids": [str(batch_a), str(batch_c)],
    }).json()["id"]
    run_c, body_c = start_run(client, analyst, combined_c, "run-c")
    approve(client, reviewer, run_c)

    cluster_points = _cluster_points(body_c["report"], 0)
    same_point, different_point = cluster_points[0], cluster_points[1]

    same_response = client.post(
        f"/api/runs/{run_c}/retests",
        headers={**analyst, "Idempotency-Key": "retest-same"},
        json={"point_id": same_point, "verdict": "same", "note": "复测一致"},
    )
    assert same_response.status_code == 201
    different_response = client.post(
        f"/api/runs/{run_c}/retests",
        headers={**analyst, "Idempotency-Key": "retest-diff"},
        json={"point_id": different_point, "verdict": "different", "note": "复测出现差异"},
    )
    assert different_response.status_code == 201
    different_id = different_response.json()["id"]

    # Replaying the same key does not create a duplicate retest.
    replay = client.post(
        f"/api/runs/{run_c}/retests",
        headers={**analyst, "Idempotency-Key": "retest-diff"},
        json={"point_id": different_point, "verdict": "different", "note": "复测出现差异"},
    )
    assert replay.json()["id"] == different_id
    listed = client.get(f"/api/runs/{run_c}/retests", headers=reader).json()
    assert len(listed) == 2

    result_c = dispatch(client, reviewer, run_c)
    paused_block = next(b for b in result_c["blocks"] if b["paused"])
    assert paused_block["cluster_id"] == 0
    assert result_c["paused"] == 1
    assert result_c["issued"] == len(result_c["blocks"]) - 1
    assert all(not b["paused"] for b in result_c["blocks"] if b["cluster_id"] != 0)

    # Orders for the other blocks were still issued despite the pause.
    orders_c = client.get("/api/maintenance-orders",
                          headers=reader, params={"run_id": str(run_c)}).json()
    issued_clusters = {o["cluster_id"] for o in orders_c}
    assert 0 not in issued_clusters
    assert len(issued_clusters) == len(result_c["blocks"]) - 1

    # Withdrawing the conflicting retest resumes the paused block.
    withdrawn = client.post(f"/api/runs/{run_c}/retests/{different_id}/withdraw", headers=analyst)
    assert withdrawn.status_code == 200
    assert withdrawn.json()["status"] == "withdrawn"

    resumed = dispatch(client, reviewer, run_c)
    assert resumed["paused"] == 0
    newly = next(b for b in resumed["blocks"] if b["cluster_id"] == 0)
    assert newly["paused"] is False and newly["order_no"]

    # Retrying dispatch never duplicates an existing order.
    again = dispatch(client, reviewer, run_c)
    assert again["skipped_existing"] == len(again["blocks"])
    assert again["issued"] == 0
    final_orders = client.get("/api/maintenance-orders",
                              headers=reader, params={"run_id": str(run_c)}).json()
    assert len({o["cluster_id"] for o in final_orders}) == len(final_orders)
    assert len(final_orders) == len(result_c["blocks"])


def test_dispatch_requires_approval_and_dispatch_role(client, auth):
    analyst = auth(client, "analyst")
    reviewer = auth(client, "reviewer")
    batch = create_batch(client, analyst, "guarded.csv", make_rows("p", 60, seed=22))
    run_id, _ = start_run(client, analyst, batch, "guarded-run")

    assert client.post(f"/api/runs/{run_id}/dispatch", headers=analyst).status_code == 403
    assert client.post(f"/api/runs/{run_id}/dispatch", headers=reviewer).status_code == 409


def test_retest_requires_key_and_rejects_noise_points(client, auth):
    analyst = auth(client, "analyst")
    reviewer = auth(client, "reviewer")
    outlier = {"id": "p-outlier", "rms_mm_s": 23.5, "sideband_ratio": 0.97, "phase_deg": 2.0}
    batch = create_batch(client, analyst, "noise.csv", make_rows("p", 60, seed=23, extra=(outlier,)))
    run_id, body = start_run(client, analyst, batch, "noise-run")
    approve(client, reviewer, run_id)

    no_key = client.post(f"/api/runs/{run_id}/retests", headers=analyst,
                         json={"point_id": "p-001", "verdict": "same"})
    assert no_key.status_code == 400

    noise_point = next(r["id"] for r in body["report"]["artifact"]["records"]
                       if r["cluster_id"] == -1)
    rejected = client.post(
        f"/api/runs/{run_id}/retests",
        headers={**analyst, "Idempotency-Key": "noise-retest"},
        json={"point_id": noise_point, "verdict": "different"},
    )
    assert rejected.status_code == 422


def test_withdraw_twice_is_conflict_and_retest_unknown_point_422(client, auth):
    analyst = auth(client, "analyst")
    reviewer = auth(client, "reviewer")
    batch = create_batch(client, analyst, "wd.csv", make_rows("p", 60, seed=24))
    run_id, _ = start_run(client, analyst, batch, "wd-run")
    approve(client, reviewer, run_id)

    created = client.post(
        f"/api/runs/{run_id}/retests",
        headers={**analyst, "Idempotency-Key": "wd-1"},
        json={"point_id": "p-001", "verdict": "same", "note": "首次复测"},
    ).json()
    first = client.post(f"/api/runs/{run_id}/retests/{created['id']}/withdraw", headers=analyst)
    assert first.status_code == 200
    second = client.post(f"/api/runs/{run_id}/retests/{created['id']}/withdraw", headers=analyst)
    assert second.status_code == 409

    unknown = client.post(
        f"/api/runs/{run_id}/retests",
        headers={**analyst, "Idempotency-Key": "wd-2"},
        json={"point_id": "p-999", "verdict": "same"},
    )
    assert unknown.status_code == 422


def test_reused_key_with_other_payload_conflicts_and_reader_is_forbidden(client, auth):
    analyst = auth(client, "analyst")
    reviewer = auth(client, "reviewer")
    reader = auth(client, "reader")
    batch = create_batch(client, analyst, "key.csv", make_rows("p", 60, seed=25))
    run_id, _ = start_run(client, analyst, batch, "key-run")
    approve(client, reviewer, run_id)

    headers = {**analyst, "Idempotency-Key": "shared-key"}
    first = client.post(f"/api/runs/{run_id}/retests", headers=headers,
                        json={"point_id": "p-001", "verdict": "same"})
    assert first.status_code == 201
    # Same key, different verdict -> conflict rather than a silent second row.
    conflict = client.post(f"/api/runs/{run_id}/retests", headers=headers,
                           json={"point_id": "p-001", "verdict": "different"})
    assert conflict.status_code == 409
    assert len(client.get(f"/api/runs/{run_id}/retests", headers=reader).json()) == 1

    # Readers and reviewers cannot record or withdraw retests.
    assert client.post(f"/api/runs/{run_id}/retests",
                       headers={**reader, "Idempotency-Key": "r"},
                       json={"point_id": "p-002", "verdict": "same"}).status_code == 403
    assert client.post(
        f"/api/runs/{run_id}/retests/{first.json()['id']}/withdraw", headers=reviewer,
    ).status_code == 403


def test_scoped_readback_follows_transfer_lineage(client, auth):
    analyst = auth(client, "analyst")
    reviewer = auth(client, "reviewer")

    batch_a = create_batch(client, analyst, "lineage-a.csv", make_rows("p", 60, seed=31))
    batch_b = create_batch(client, analyst, "lineage-b.csv",
                           make_rows("p", 60, seed=31) + new_points("q", 1, 36))
    combined = client.post("/api/motor-sweeps/combine", headers=analyst, json={
        "name": "lineage-combined.csv", "dataset_ids": [str(batch_a), str(batch_b)],
    }).json()["id"]

    run_one, _ = start_run(client, analyst, combined, "lineage-run-1")
    approve(client, reviewer, run_one, note="第一轮合批审核通过。")
    first = dispatch(client, reviewer, run_one)
    number = first["blocks"][0]["order_no"]

    # Re-run on the same combined batch; representatives stay in their blocks.
    run_two, _ = start_run(client, analyst, combined, "lineage-run-2")
    approve(client, reviewer, run_two, note="第二轮合批审核通过。")
    second = dispatch(client, reviewer, run_two)
    assert any(b["transferred_from"] for b in second["blocks"])

    reader = auth(client, "reader")
    # The original run's evidence remains reachable by its original number.
    original = client.get(
        f"/api/maintenance-orders/by-number/{number}",
        headers=reader, params={"run_id": str(run_one)},
    )
    assert original.status_code == 200
    assert original.json()["run_id"] == str(run_one)

    # A run that never held the number cannot read it.
    batch_c = create_batch(client, analyst, "lineage-c.csv", new_points("r", 1, 36))
    run_other, _ = start_run(client, analyst, batch_c, "lineage-run-other")
    missing = client.get(
        f"/api/maintenance-orders/by-number/{number}",
        headers=reader, params={"run_id": str(run_other)},
    )
    assert missing.status_code == 404
