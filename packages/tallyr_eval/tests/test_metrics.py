import pandas as pd
import pytest

from tallyr_eval import (
    flag_metrics,
    matching_metrics,
    recall_by_problem,
    variant_false_flag_rate,
)


def test_matching_metrics_on_a_hand_made_example() -> None:
    df = pd.DataFrame(
        {
            "true_po_ids": [("PO1",), ("PO2",), ("PO3",), ("PO4", "PO5")],
            "pred_po_ids": [("PO1",), ("PO9",), (), ("PO5", "PO4")],
        }
    )
    result = matching_metrics(df)
    assert result["match_rate"] == pytest.approx(0.75)
    assert result["precision"] == pytest.approx(2 / 3)
    assert result["recall"] == pytest.approx(0.5)


FLAGS = pd.DataFrame(
    {
        "problem": [
            "clean",
            "clean",
            "price_mismatch",
            "price_mismatch",
            "bank_change",
            "vendor_name_variant",
        ],
        "needs_review": [False, False, True, True, True, False],
        "flagged": [False, True, True, False, True, True],
    }
)


def test_flag_metrics_on_a_hand_made_example() -> None:
    result = flag_metrics(FLAGS)
    assert result["review_rate"] == pytest.approx(4 / 6)
    assert result["precision"] == pytest.approx(0.5)
    assert result["recall"] == pytest.approx(2 / 3)


def test_recall_by_problem_covers_review_problems_only() -> None:
    assert recall_by_problem(FLAGS) == {"bank_change": 1.0, "price_mismatch": 0.5}


def test_variant_false_flag_rate() -> None:
    assert variant_false_flag_rate(FLAGS) == pytest.approx(1.0)
