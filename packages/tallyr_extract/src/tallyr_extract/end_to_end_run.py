import argparse
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from tallyr_eval import (
    build_truth,
    join,
    matching_metrics,
    routing_metrics,
    vendor_bootstrap,
)
from tallyr_eval.baseline import run_baseline
from tallyr_extract.dataset import read_words
from tallyr_extract.end_to_end import UNREADABLE, run_extracted
from tallyr_extract.extract_run import ENGINE
from tallyr_extract.ocr import cache_path, read_cache
from tallyr_extract.scan import LEVELS
from tallyr_synth import read_items, read_split

Metric = Callable[[pd.DataFrame], float]
METRICS: dict[str, Metric] = {
    "automation rate": lambda d: routing_metrics(d)["automation_rate"],
    "error rate among auto-posted": lambda d: routing_metrics(d)["error_rate"],
    "match recall": lambda d: matching_metrics(d)["recall"],
    "unreadable, sent to review": lambda d: float(
        d["reasons"].map(lambda reasons: UNREADABLE in reasons).mean()
    ),
}


def _format(result: dict[str, float]) -> str:
    return f"{result['estimate']:.3f} [{result['low']:.3f}, {result['high']:.3f}]"


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tallyr_extract.end_to_end_run",
        description="Compare the baseline pipeline on printed fields and on OCR output",
    )
    parser.add_argument("--split", default="validation")
    parser.add_argument("--levels", nargs="+", choices=LEVELS, default=list(LEVELS))
    parser.add_argument("--engine", default=ENGINE)
    parser.add_argument("--out", type=Path, default=Path("data/ocr"))
    parser.add_argument("--data", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--rendered", type=Path, default=Path("data/rendered"))
    parser.add_argument("--template", type=int, help="only documents of this template")
    parser.add_argument("--boot", type=int, default=1000)
    args = parser.parse_args()
    split = read_split(args.data, args.split)
    items = read_items(args.data)
    truth = build_truth(split)
    reference = join(truth, run_baseline(split, items, fuzzy_items=True))
    for level in args.levels:
        pages = read_cache(cache_path(args.out, args.engine, args.split, level))
        if args.template is not None:
            templates = {
                p.key: p.template_id for p in read_words(args.rendered / args.split)
            }
            pages = {k: v for k, v in pages.items() if templates[k] == args.template}
        if not pages:
            print(f"\n{level}: no OCR pages to score")
            continue
        extracted = join(truth, run_extracted(split, items, pages))
        chosen = reference["invoice_key"].isin(set(pages))
        printed, read = reference[chosen], extracted[chosen]
        print(f"\n{level}: {len(pages)} documents")
        print(f"{'':<30}{'printed fields':>24}{'read from OCR':>24}")
        for name, metric in METRICS.items():
            a = vendor_bootstrap(printed, metric, args.boot)
            b = vendor_bootstrap(read, metric, args.boot)
            print(f"{name:<30}{_format(a):>24}{_format(b):>24}")


if __name__ == "__main__":
    main()
