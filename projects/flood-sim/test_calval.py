"""Tests for the pass rules of calval.py (CALVAL_PLAN.md). Run: pytest -q test_calval.py"""
import calval


def test_flood_event_rules():
    # 4 sensors: 3 observed flooded; model floods 2 of them and 1 dry sensor.
    rs = [("a", 0.50, 0.45), ("b", 0.30, 0.35), ("c", 0.20, 0.05), ("d", 0.02, 0.15)]
    j = calval.judge(rs, flood=True)
    assert (j["hits"], j["misses"], j["false_alarms"]) == (2, 1, 1)
    assert j["frac_within_0p10m"] == 0.5          # a, b within 0.10 m; c, d not
    assert j["P1_depth"] and j["P2_flooded"] and j["pass"]   # POD 2/3, FAR 1/3
    # A model that floods nothing fails P2 when sensors were flooded.
    j0 = calval.judge([(n, o, 0.0) for n, o, _ in rs], flood=True)
    assert not j0["P2_flooded"] and not j0["pass"]


def test_dry_event_allows_one_false_alarm():
    one = [("a", 0.02, 0.12), ("b", 0.03, 0.05)]
    two = [("a", 0.02, 0.12), ("b", 0.03, 0.11)]
    assert calval.judge(one, flood=False)["pass"]
    assert not calval.judge(two, flood=False)["pass"]
    assert calval.judge(two, flood=False, drop=("b",))["pass"]
