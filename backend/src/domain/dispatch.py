"""Plan maintenance-order dispatch from a clustering run and its retests.

A DBSCAN label is a single density-connected component: every point sharing a
non-noise label belongs to the same core-connected block. A maintenance order is
one per block. Retests are grouped by (run_id, cluster_id); one active
"different" verdict in a group pauses only that block while the others proceed.
"""


def _index_records(report):
    records = report["artifact"]["records"]
    by_point = {record["id"]: record for record in records}
    clusters = {}
    for catalog in report["diagnostics"]["mode_catalog"]:
        clusters[catalog["cluster_id"]] = {
            "representative_id": catalog["representative"],
            "members": catalog["members"],
        }
    for record in records:
        if record["cluster_id"] >= 0:
            clusters.setdefault(record["cluster_id"], {"representative_id": None, "members": 0})
    return by_point, clusters


def plan(report, active_retests, prior_orders):
    """Pure dispatch plan.

    prior_orders: rows from earlier runs, each carrying order_no,
    representative_id, created_at and id. Returns one decision per cluster.
    """
    by_point, clusters = _index_records(report)
    decisions = []
    for cluster_id in sorted(clusters):
        group = [item for item in active_retests if item["cluster_id"] == cluster_id]
        paused = any(item["verdict"] == "different" for item in group)
        transfer = None
        if not paused:
            candidates = [
                order for order in prior_orders
                if by_point.get(order["representative_id"], {}).get("cluster_id") == cluster_id
            ]
            if candidates:
                transfer = max(candidates, key=lambda item: (item["created_at"], item["order_no"]))
        decisions.append({
            "cluster_id": cluster_id,
            "representative_id": clusters[cluster_id]["representative_id"],
            "members": clusters[cluster_id]["members"],
            "paused": paused,
            "retest_same": any(item["verdict"] == "same" for item in group),
            "transferred_from": None if transfer is None else transfer["id"],
            "reuse_order_no": None if transfer is None else transfer["order_no"],
        })
    return decisions
