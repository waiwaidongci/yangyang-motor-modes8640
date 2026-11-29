from src.database import pool
from src.domain import dispatch as dispatch_domain
from src.enums import RunState, Verdict
from src.errors import Problem
from src.models import audit, maintenance, retests, reviews, runs


def _evidence(run, decision, order_no, active_group):
    report = run["report"]
    return {
        "order_no": order_no,
        "run_id": str(run["id"]),
        "dataset_id": str(run["dataset_id"]),
        "dataset_sha256": report["dataset_sha256"],
        "parameters": run["parameters"],
        "cluster_id": decision["cluster_id"],
        "representative_id": decision["representative_id"],
        "members": decision["members"],
        "noise_fraction": report["metrics"]["noise_fraction"],
        "transferred_from": str(decision["transferred_from"]) if decision["transferred_from"] else None,
        "retest_same": decision["retest_same"],
        "retest_ids": [str(item["id"]) for item in active_group],
        "recorded_at": str(run["finished_at"]),
    }


def dispatch(run_id, actor_id):
    with pool.connection() as conn:
        run = runs.retrieve(conn, run_id, lock=True)
        if run is None:
            raise Problem(404, "run_missing", "Run was not found.")
        if run["state"] != RunState.SUCCEEDED:
            raise Problem(409, "run_not_complete", "Dispatch requires a successful run.")
        review = reviews.retrieve(conn, run_id)
        if review is None or review["verdict"] != Verdict.APPROVE:
            raise Problem(409, "dispatch_not_approved", "Dispatch requires a reviewed idle run.")

        active = retests.active_for_run(conn, run_id)
        point_ids = [record["id"] for record in run["report"]["artifact"]["records"]]
        prior = [order for order in maintenance.prior_orders(conn, point_ids)
                 if order["run_id"] != run_id]
        decisions = dispatch_domain.plan(run["report"], active, prior)
        already = {order["cluster_id"]: order for order in maintenance.existing_for_run(conn, run_id)}

        blocks, issued, paused, skipped = [], 0, 0, 0
        for decision in decisions:
            group = [item for item in active if item["cluster_id"] == decision["cluster_id"]]
            if decision["paused"]:
                paused += 1
                order_no = already.get(decision["cluster_id"], {}).get("order_no")
                blocks.append({**decision, "order_no": order_no,
                               "transferred_from": decision["transferred_from"]})
                audit.record(conn, actor_id, "dispatch.block_paused", run_id, {
                    "cluster_id": decision["cluster_id"],
                    "retest_ids": [str(item["id"]) for item in group],
                })
                continue
            if decision["cluster_id"] in already:
                skipped += 1
                blocks.append({**decision, "order_no": already[decision["cluster_id"]]["order_no"]})
                continue
            order_no = decision["reuse_order_no"] or maintenance.next_order_no(conn)
            evidence = _evidence(run, decision, order_no, group)
            order = maintenance.insert(
                conn, run_id, decision["cluster_id"], order_no,
                decision["representative_id"], decision["transferred_from"], evidence, actor_id,
            )
            issued += 1
            blocks.append({**decision, "order_no": order["order_no"] if order else order_no})
            audit.record(conn, actor_id,
                         "dispatch.transferred" if decision["transferred_from"] else "dispatch.issued",
                         order["id"] if order else run_id, evidence)
    return {"run_id": run_id, "issued": issued, "paused": paused,
            "skipped_existing": skipped, "blocks": blocks}


def readback(order_no, run_id=None):
    with pool.connection() as conn:
        orders = maintenance.by_number(conn, order_no, run_id)
    if not orders:
        raise Problem(404, "order_missing", "No maintenance order carries that number.")
    return orders if len(orders) > 1 else orders[0]


def list_orders(run_id, limit, offset):
    with pool.connection() as conn:
        if run_id is not None and runs.retrieve(conn, run_id) is None:
            raise Problem(404, "run_missing", "Run was not found.")
        return maintenance.latest(conn, run_id, limit, offset)


def order_detail(order_id):
    with pool.connection() as conn:
        order = maintenance.retrieve(conn, order_id)
    if order is None:
        raise Problem(404, "order_missing", "Maintenance order was not found.")
    return order
