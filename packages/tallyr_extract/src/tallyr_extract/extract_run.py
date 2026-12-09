import argparse
from pathlib import Path

from tallyr_extract.dataset import read_words
from tallyr_extract.extract_rules import extract
from tallyr_extract.extract_score import FIELDS, field_matches, score_extraction
from tallyr_extract.ocr import cache_path, read_cache
from tallyr_extract.scan import LEVELS
from tallyr_synth import read_split

ENGINE = "doctr-fast_base-crnn_vgg16_bn"


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tallyr_extract.extract_run",
        description="Score the rule-based extractor on cached OCR",
    )
    parser.add_argument("--split", default="validation")
    parser.add_argument("--levels", nargs="+", choices=LEVELS, default=list(LEVELS))
    parser.add_argument("--engine", default=ENGINE)
    parser.add_argument("--rendered", type=Path, default=Path("data/rendered"))
    parser.add_argument("--out", type=Path, default=Path("data/ocr"))
    parser.add_argument("--data", type=Path, default=Path("data/synthetic"))
    parser.add_argument(
        "--show", type=int, default=0, help="failing documents to print"
    )
    args = parser.parse_args()
    templates = {p.key: p.template_id for p in read_words(args.rendered / args.split)}
    invoices = read_split(args.data, args.split).invoices
    for level in args.levels:
        cached = read_cache(cache_path(args.out, args.engine, args.split, level))
        if not cached:
            print(f"\n{level}: no OCR cache, run ocr_run first")
            continue
        keys = sorted(cached)
        truth = [invoices[key].invoice for key in keys]
        got = [extract(cached[key].words) for key in keys]
        report = score_extraction(truth, got)
        print(f"\n{level}: {len(keys)} documents")
        for name in (*FIELDS, "lines_fuzzy", "document", "usable"):
            print(f"{name:<16}{report[name]:>7.3f}")
        unknown = sum(any(x.quantity is None for x in g.lines) for g in got)
        print(f"documents with an unknown quantity: {unknown}")
        for number in sorted({templates[key] for key in keys}):
            rows = [i for i, key in enumerate(keys) if templates[key] == number]
            rate = score_extraction([truth[i] for i in rows], [got[i] for i in rows])
            print(
                f"template {number}: exact {rate['document']:.3f}, "
                f"usable {rate['usable']:.3f} of {len(rows)}"
            )
        shown = 0
        for key, g, t in zip(keys, got, truth, strict=True):
            for field in FIELDS:
                if shown < args.show and not field_matches(field, g, t):
                    print(f"  key {key} {field}: printed {getattr(t, field)!r}")
                    print(f"    read    {getattr(g, field)!r}")
                    shown += 1


if __name__ == "__main__":
    main()
