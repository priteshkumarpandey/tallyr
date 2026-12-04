import pandas as pd

from tallyr_synth import Problem


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else float("nan")


def matching_metrics(df: pd.DataFrame) -> dict[str, float]:
    correct = sum(
        set(true) == set(pred)
        for true, pred in zip(df["true_po_ids"], df["pred_po_ids"], strict=True)
    )
    matched = sum(len(pred) > 0 for pred in df["pred_po_ids"])
    return {
        "match_rate": _ratio(matched, len(df)),
        "precision": _ratio(correct, matched),
        "recall": _ratio(correct, len(df)),
    }


def flag_metrics(df: pd.DataFrame) -> dict[str, float]:
    flagged = df["flagged"].astype(bool)
    caught = int((flagged & df["needs_review"]).sum())
    return {
        "review_rate": _ratio(int(flagged.sum()), len(df)),
        "precision": _ratio(caught, int(flagged.sum())),
        "recall": _ratio(caught, int(df["needs_review"].sum())),
    }


def recall_by_problem(df: pd.DataFrame) -> dict[str, float]:
    needing_review = df[df["needs_review"]]
    return {
        str(name): float(group["flagged"].mean())
        for name, group in needing_review.groupby("problem")
    }


def variant_false_flag_rate(df: pd.DataFrame) -> float:
    variants = df[df["problem"] == Problem.VENDOR_NAME_VARIANT.value]
    return _ratio(int(variants["flagged"].sum()), len(variants))
