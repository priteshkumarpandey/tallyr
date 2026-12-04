import numpy as np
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


def with_outcomes(df: pd.DataFrame) -> pd.DataFrame:
    correct = np.array(
        [
            set(true) == set(pred)
            for true, pred in zip(df["true_po_ids"], df["pred_po_ids"], strict=True)
        ],
        dtype=bool,
    )
    needs_review = df["needs_review"].to_numpy(dtype=bool)
    return df.assign(match_correct=correct, is_error=~correct | needs_review)
