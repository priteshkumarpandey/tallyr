import math

import pandas as pd
import pytest

from tallyr_eval import (
    automation_curve,
    budget_metrics,
    operating_point,
    routing_metrics,
    threshold_for_error,
)

SCORES = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0]
NEEDS_REVIEW = [True, False, True, False, False, True, False, False, False, True]
BUDGET = pd.DataFrame({"score": SCORES, "needs_review": NEEDS_REVIEW})

SCORED = pd.DataFrame(
    {
        "vendor_id": ["A", "A", "B", "B"],
        "true_po_ids": [("PO1",), ("PO2",), ("PO3",), ("PO4",)],
        "pred_po_ids": [("PO1",), ("PO2",), ("PO3",), ("PO9",)],
        "needs_review": [False, False, True, False],
        "score": [0.1, 0.2, 0.2, 0.9],
    }
)


def test_small_budget_is_limited_by_the_ceiling() -> None:
    assert budget_metrics(BUDGET, 0.2) == pytest.approx(
        {"recall": 0.25, "precision": 0.5, "ceiling": 0.5, "random_recall": 0.2}
    )


def test_large_budget_reaches_a_full_ceiling() -> None:
    assert budget_metrics(BUDGET, 0.5) == pytest.approx(
        {"recall": 0.5, "precision": 0.4, "ceiling": 1.0, "random_recall": 0.5}
    )


def test_curve_has_one_point_per_distinct_score() -> None:
    curve = automation_curve(SCORED)
    assert curve["threshold"].tolist() == pytest.approx([0.1, 0.2, 0.9])
    assert curve["automation_rate"].tolist() == pytest.approx([0.25, 0.75, 1.0])
    assert curve["error_rate"].tolist() == pytest.approx([0.0, 1 / 3, 0.5])


def test_threshold_for_error_picks_the_most_automation() -> None:
    curve = automation_curve(SCORED)
    assert threshold_for_error(curve, 0.0) == pytest.approx(0.1)
    assert threshold_for_error(curve, 0.4) == pytest.approx(0.2)
    assert threshold_for_error(curve, 0.5) == pytest.approx(0.9)


def test_threshold_for_error_is_nan_when_unreachable() -> None:
    assert math.isnan(threshold_for_error(automation_curve(SCORED), -0.1))


def test_operating_point_matches_the_curve() -> None:
    assert operating_point(SCORED, 0.2) == pytest.approx(
        {"automation_rate": 0.75, "error_rate": 1 / 3}
    )


def test_routing_metrics_use_the_route_column() -> None:
    routed = SCORED.assign(route=["auto", "review", "auto", "auto"])
    assert routing_metrics(routed) == pytest.approx(
        {"automation_rate": 0.75, "error_rate": 2 / 3}
    )
