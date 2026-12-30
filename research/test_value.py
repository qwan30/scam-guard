import pytest

from research.value import capacity, monthly, report, unit_costs


def test_attempt_pools_and_missing_data():
    assert unit_costs([20, 5], 5, 2, 2, 1)["per_correct_vnd"] == 30
    assert unit_costs([0], 0, 1, 1, 1)["per_correct_vnd"] == 0
    for costs in ([], [20, None]):
        assert unit_costs(costs, 0, 1, 1, 1)["total_vnd"] is None
    assert unit_costs([1], 0, 0, 0, 0)["per_1k_vnd"] is None
    assert unit_costs([1], 0, 1, 0, 0)["per_correct_vnd"] is None


def test_plan_examples():
    data = report()
    assert data["measured"]["cost_vnd"] is None
    scenarios = data["monthly_assumptions"]
<<<<<<< HEAD
    for name, net in zip(
        ("low", "base", "high", "half_compute", "double_reviews"),
        (-13540000, -7600000, 64160000, -6100000, -12100000),
        strict=True,
    ):
        assert scenarios[name]["net_vnd"] == pytest.approx(net)
    assert scenarios["base"]["break_even_share"] == pytest.approx(13.6 / 30)
    assert scenarios["base"]["break_even_coverage"] == pytest.approx(13.6 / 60)
    assert monthly(0, 0.1, 0.6, 0.5, 0.2, 5, 0.2)["break_even_share"] is None
    assert capacity(200)["minimum_staff"] == 10
    assert capacity(200)["backlog_growth_hour"] == pytest.approx(45.7528)
    assert [x["margin_breached"] for x in data["completion_assumptions"]] == [
        False,
        True,
        True,
    ]
=======
    for name, net in zip(("low", "base", "high", "half_compute", "double_reviews"),
                         (-13540000, -7600000, 64160000, -6100000, -12100000), strict=True):
        assert scenarios[name]["net_vnd"] == pytest.approx(net)
    assert scenarios["base"]["break_even_share"] == pytest.approx(13.6 / 30)
    assert scenarios["base"]["break_even_coverage"] == pytest.approx(13.6 / 60)
    assert monthly(0, .1, .6, .5, .2, 5, .2)["break_even_share"] is None
    assert capacity(200)["minimum_staff"] == 10
    assert capacity(200)["backlog_growth_hour"] == pytest.approx(45.7528)
    assert [x["margin_breached"] for x in data["completion_assumptions"]] == [False, True, True]
>>>>>>> codex/v52-value
