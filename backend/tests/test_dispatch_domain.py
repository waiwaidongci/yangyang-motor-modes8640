from datetime import datetime, timezone

from src.domain import dispatch as dispatch_domain


def _report():
    records = []
    catalog = []
    points = {"a": 0, "b": 0, "c": 1, "d": 1, "e": 2, "f": 2}
    for point_id, cluster_id in points.items():
        records.append({"id": point_id, "cluster_id": cluster_id,
                        "membership": "core", "review": False})
    for cluster_id, rep in ((0, "a"), (1, "c"), (2, "e")):
        catalog.append({"cluster_id": cluster_id, "members": 2, "representative": rep})
    return {
        "metrics": {"noise_fraction": 0.0},
        "diagnostics": {"mode_catalog": catalog},
        "artifact": {"records": records},
    }


def _order(id_, order_no, representative_id, created_at):
    return {"id": id_, "order_no": order_no, "representative_id": representative_id,
            "created_at": created_at}


def _retest(cluster_id, verdict, point_id):
    return {"cluster_id": cluster_id, "verdict": verdict, "point_id": point_id}


def test_plan_issues_every_block_without_retests():
    decisions = dispatch_domain.plan(_report(), [], [])
    assert [d["cluster_id"] for d in decisions] == [0, 1, 2]
    assert all(not d["paused"] for d in decisions)
    assert all(d["transferred_from"] is None for d in decisions)


def test_one_different_retest_pauses_only_its_block():
    retests = [_retest(0, "different", "a"), _retest(0, "same", "b")]
    decisions = dispatch_domain.plan(_report(), retests, [])
    by_cluster = {d["cluster_id"]: d for d in decisions}
    assert by_cluster[0]["paused"] is True
    assert by_cluster[1]["paused"] is False
    assert by_cluster[2]["paused"] is False


def test_same_verdict_marks_group_without_pausing():
    decisions = dispatch_domain.plan(_report(), [_retest(1, "same", "c")], [])
    block = next(d for d in decisions if d["cluster_id"] == 1)
    assert block["paused"] is False
    assert block["retest_same"] is True


def test_prior_order_number_transfers_when_representative_shares_block():
    prior = [_order("11111111-1111-1111-1111-111111111111", "JX-20261120-0007", "c",
                    datetime(2026, 11, 20, tzinfo=timezone.utc))]
    decisions = dispatch_domain.plan(_report(), [], prior)
    block = next(d for d in decisions if d["cluster_id"] == 1)
    assert block["reuse_order_no"] == "JX-20261120-0007"
    assert block["transferred_from"] == prior[0]["id"]


def test_paused_block_never_transfers_even_with_matching_prior_order():
    prior = [_order("11111111-1111-1111-1111-111111111111", "JX-20261120-0007", "a",
                    datetime(2026, 11, 20, tzinfo=timezone.utc))]
    decisions = dispatch_domain.plan(_report(), [_retest(0, "different", "a")], prior)
    block = next(d for d in decisions if d["cluster_id"] == 0)
    assert block["paused"] is True
    assert block["transferred_from"] is None
    assert block["reuse_order_no"] is None


def test_prior_order_on_noise_representative_does_not_transfer():
    prior = [_order("11111111-1111-1111-1111-111111111111", "JX-20261120-0008", "ghost",
                    datetime(2026, 11, 20, tzinfo=timezone.utc))]
    decisions = dispatch_domain.plan(_report(), [], prior)
    assert all(d["transferred_from"] is None for d in decisions)
