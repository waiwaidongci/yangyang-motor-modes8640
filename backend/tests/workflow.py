"""Reusable workflow helpers for HTTP integration tests."""
import time

from src.database import pool
from src.services.compute import process_one


def create_batch(client, headers, name, rows):
    response = client.post("/api/motor-sweeps", headers=headers,
                           json={"name": name, "rows": rows})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _settled(run_id):
    with pool.connection() as conn:
        row = conn.execute("SELECT state FROM runs WHERE id=%s", (run_id,)).fetchone()
    return row is not None and row["state"] in ("succeeded", "failed")


def run_until_done(run_id=None, timeout=30.0):
    """Drain the in-process queue, tolerating slow local commits that keep a
    freshly queued row momentarily unclaimable."""
    deadline = time.time() + timeout
    while True:
        if process_one():
            continue
        if run_id is None:
            return  # queue drained; nothing specific to wait for
        if _settled(run_id):
            return
        if time.time() >= deadline:
            raise AssertionError("queued run was not processed in time")
        time.sleep(0.05)


def start_run(client, headers, dataset_id, key, epsilon=None):
    payload = {"dataset_id": str(dataset_id)}
    if epsilon is not None:
        payload["parameters"] = {"epsilon": epsilon}
    response = client.post("/api/runs", headers={**headers, "Idempotency-Key": key}, json=payload)
    assert response.status_code == 202, response.text
    run_id = response.json()["id"]
    run_until_done(run_id)
    detail = client.get(f"/api/runs/{run_id}", headers=headers)
    assert detail.status_code == 200
    body = detail.json()
    assert body["state"] == "succeeded", body
    return run_id, body


def approve(client, reviewer_headers, run_id, note="复核通过，密度指标满足门槛。"):
    response = client.put(f"/api/runs/{run_id}/review", headers=reviewer_headers,
                          json={"verdict": "approve", "note": note})
    assert response.status_code == 200, response.text


def dispatch(client, reviewer_headers, run_id):
    response = client.post(f"/api/runs/{run_id}/dispatch", headers=reviewer_headers)
    assert response.status_code == 200, response.text
    return response.json()
