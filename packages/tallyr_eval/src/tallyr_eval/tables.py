import pandas as pd

from tallyr_synth import Problem, SplitData

REVIEW_PROBLEMS = frozenset(Problem) - {Problem.VENDOR_NAME_VARIANT}
REQUIRED_PREDICTIONS = {"invoice_key", "pred_po_ids", "flagged", "route"}


def build_truth(split: SplitData) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_key": key,
            "vendor_id": x.invoice.vendor_id,
            "true_po_ids": tuple(sorted(x.po_ids)),
            "problem": x.problem.value if x.problem else "clean",
            "needs_review": x.problem in REVIEW_PROBLEMS,
            "has_po_ref": x.invoice.po_number is not None,
            "multi_po": len(x.po_ids) > 1,
        }
        for key, x in enumerate(split.invoices)
    )


def join(truth: pd.DataFrame, predictions: pd.DataFrame) -> pd.DataFrame:
    missing = REQUIRED_PREDICTIONS - set(predictions.columns)
    if missing:
        raise ValueError(f"predictions lack columns: {sorted(missing)}")
    keys = predictions["invoice_key"]
    if keys.duplicated().any() or set(keys) != set(truth["invoice_key"]):
        raise ValueError("predictions must cover every invoice exactly once")
    return truth.merge(predictions, on="invoice_key", validate="one_to_one")
