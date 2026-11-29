from src.database import pool
from src.enums import RetestStatus, RunState
from src.errors import Problem
from src.models import audit, retests, runs


def _point_cluster(run, point_id):
    for record in run["report"]["artifact"]["records"]:
        if record["id"] == point_id:
            return record["cluster_id"]
    return None


def create_retest(run_id, data, actor_id, request_key):
    if request_key is None:
        raise Problem(400, "request_key_required", "Retests require an Idempotency-Key header.")
    with pool.connection() as conn:
        run = runs.retrieve(conn, run_id, lock=True)
        if run is None:
            raise Problem(404, "run_missing", "Run was not found.")
        if run["state"] != RunState.SUCCEEDED:
            raise Problem(409, "run_not_complete", "Retests require a successful run.")
        cluster_id = _point_cluster(run, data.point_id)
        if cluster_id is None:
            raise Problem(422, "point_not_in_run", "The measured point is not part of this run.")
        if cluster_id < 0:
            raise Problem(422, "point_is_noise", "Noise points have no connected block to retest.")
        item, created = retests.create(
            conn, run_id, cluster_id, data.point_id, data.verdict.value, actor_id, request_key, data.note,
        )
        if not created:
            if (item["run_id"] != run_id or item["point_id"] != data.point_id
                    or item["verdict"] != data.verdict.value):
                raise Problem(409, "request_key_conflict",
                              "Use a different idempotency key for this retest.")
        else:
            audit.record(conn, actor_id, "retest.recorded", item["id"], {
                "run_id": str(run_id), "cluster_id": cluster_id,
                "point_id": data.point_id, "verdict": data.verdict.value,
            })
    return item, created


def list_retests(run_id, limit, offset):
    with pool.connection() as conn:
        if run_id is not None and runs.retrieve(conn, run_id) is None:
            raise Problem(404, "run_missing", "Run was not found.")
        return retests.latest(conn, run_id, limit, offset)


def withdraw_retest(retest_id, actor_id):
    with pool.connection() as conn:
        existing = retests.retrieve(conn, retest_id, lock=True)
        if existing is None:
            raise Problem(404, "retest_missing", "Retest was not found.")
        if existing["status"] == RetestStatus.WITHDRAWN:
            raise Problem(409, "retest_withdrawn", "This retest was already withdrawn.")
        retests.withdraw(conn, retest_id)
        audit.record(conn, actor_id, "retest.withdrawn", retest_id, {
            "run_id": str(existing["run_id"]), "cluster_id": existing["cluster_id"],
        })
        return retests.retrieve(conn, retest_id)
