import pandas as pd
import pytest

from tallyr_eval import build_truth, join
from tallyr_synth import Problem, SynthConfig, build_dataset

CONFIG = SynthConfig(n_vendors=40, n_items=200, n_purchase_orders=3000)
_, SPLITS = build_dataset(CONFIG)
TEST = SPLITS["test"]
TRUTH = build_truth(TEST)


def _predictions(keys: list[int]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_key": keys,
            "pred_po_ids": [()] * len(keys),
            "flagged": False,
            "route": "review",
        }
    )


def test_truth_has_one_row_per_invoice_in_date_order() -> None:
    dates = [x.invoice.invoice_date for x in TEST.invoices]
    assert dates == sorted(dates)
    assert TRUTH["invoice_key"].tolist() == list(range(len(TEST.invoices)))


def test_truth_marks_review_problems_only() -> None:
    expected = [
        x.problem not in (None, Problem.VENDOR_NAME_VARIANT) for x in TEST.invoices
    ]
    assert TRUTH["needs_review"].tolist() == expected
    assert not TRUTH.loc[TRUTH["problem"] == "clean", "needs_review"].any()


def test_join_pairs_truth_with_predictions() -> None:
    joined = join(TRUTH, _predictions(TRUTH["invoice_key"].tolist()))
    assert len(joined) == len(TRUTH)
    assert {"true_po_ids", "pred_po_ids", "flagged"} <= set(joined.columns)


def test_join_rejects_missing_invoices() -> None:
    keys = TRUTH["invoice_key"].tolist()
    with pytest.raises(ValueError):
        join(TRUTH, _predictions(keys[:-1]))


def test_join_rejects_duplicate_predictions() -> None:
    keys = TRUTH["invoice_key"].tolist()
    with pytest.raises(ValueError):
        join(TRUTH, _predictions([*keys, keys[0]]))
