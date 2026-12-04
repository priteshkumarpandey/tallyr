import argparse
import math
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from tallyr_eval import (
    build_truth,
    flag_metrics,
    join,
    matching_metrics,
    recall_by_problem,
    routing_metrics,
    variant_false_flag_rate,
    vendor_bootstrap,
)
from tallyr_eval.baseline.runner import run_baseline
from tallyr_synth import read_items, read_split

Metric = Callable[[pd.DataFrame], float]


def _recall_of(problem: str) -> Metric:
    return lambda d: recall_by_problem(d).get(problem, math.nan)


def _line(name: str, df: pd.DataFrame, metric: Metric, n_boot: int) -> None:
    r = vendor_bootstrap(df, metric, n_boot)
    print(f"{name:<38}{r['estimate']:.3f}  [{r['low']:.3f}, {r['high']:.3f}]")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tallyr_eval.baseline", description="Score the rule-based baseline"
    )
    parser.add_argument(
        "--split",
        choices=["train", "validation", "test", "validation_hard", "test_hard"],
        default="validation",
    )
    parser.add_argument("--data", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--boot", type=int, default=1000)
    parser.add_argument("--baseline", choices=["v1", "v2"], default="v1")
    args = parser.parse_args()
    split = read_split(args.data, args.split)
    predictions = run_baseline(
        split, read_items(args.data), fuzzy_items=args.baseline == "v2"
    )
    joined = join(build_truth(split), predictions)
    no_ref = joined[~joined["has_po_ref"]]
    multi = joined[joined["multi_po"]]
    rows: list[tuple[str, pd.DataFrame, Metric]] = [
        (
            "vendor resolution accuracy",
            joined,
            lambda d: float((d["pred_vendor_id"] == d["vendor_id"]).mean()),
        ),
        ("match recall, all", joined, lambda d: matching_metrics(d)["recall"]),
        (
            "match recall, no PO reference",
            no_ref,
            lambda d: matching_metrics(d)["recall"],
        ),
        ("match recall, multi-PO", multi, lambda d: matching_metrics(d)["recall"]),
        ("automation rate", joined, lambda d: routing_metrics(d)["automation_rate"]),
        (
            "error rate among auto-posted",
            joined,
            lambda d: routing_metrics(d)["error_rate"],
        ),
        ("review rate", joined, lambda d: flag_metrics(d)["review_rate"]),
        ("review precision", joined, lambda d: flag_metrics(d)["precision"]),
        ("review recall", joined, lambda d: flag_metrics(d)["recall"]),
        ("false-flag rate, name variants", joined, variant_false_flag_rate),
    ]
    print(f"rule baseline on {args.split}: {len(joined)} invoices")
    for name, part, metric in rows:
        _line(name, part, metric, args.boot)
    print("recall by problem type (cases)")
    needing_review = joined[joined["needs_review"]]
    for problem in sorted(needing_review["problem"].unique()):
        cases = int((joined["problem"] == problem).sum())
        _line(f"  {problem} ({cases})", joined, _recall_of(str(problem)), args.boot)


if __name__ == "__main__":
    main()
