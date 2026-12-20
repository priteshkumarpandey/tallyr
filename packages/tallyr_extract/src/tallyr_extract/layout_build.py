import argparse
from pathlib import Path

from tallyr_extract.dataset import read_words
from tallyr_extract.doctr_engine import DoctrEngine
from tallyr_extract.layout_data import (
    LayoutExample,
    level_for,
    make_example,
    write_examples,
)
from tallyr_extract.ocr import pick_keys, run_ocr
from tallyr_extract.scan import LEVELS


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tallyr_extract.layout_build",
        description="Read pages with OCR and label every word for training",
    )
    parser.add_argument("--split", default="train")
    parser.add_argument("--level", choices=LEVELS, help="one noise level for all pages")
    parser.add_argument(
        "--limit", type=int, help="spread this many pages over the split"
    )
    parser.add_argument("--rendered", type=Path, default=Path("data/rendered"))
    parser.add_argument("--out", type=Path, default=Path("data/ocr"))
    parser.add_argument("--layout", type=Path, default=Path("data/layout"))
    args = parser.parse_args()
    truth = {p.key: p for p in read_words(args.rendered / args.split)}
    keys = pick_keys(sorted(truth), args.limit)
    groups: dict[str, list[int]] = {}
    for key in keys:
        groups.setdefault(args.level or level_for(key), []).append(key)
    engine = DoctrEngine()
    print(f"engine {engine.name} on {engine.device}")
    examples: list[LayoutExample] = []
    for level, group in groups.items():
        print(f"{level}: {len(group)} pages")
        pages = run_ocr(engine, args.rendered, args.out, args.split, level, keys=group)
        examples += [make_example(truth[k], pages[k], level) for k in group]
    examples.sort(key=lambda example: example.key)
    name = f"{args.split}_{args.level}" if args.level else args.split
    path = args.layout / f"{name}.jsonl"
    write_examples(path, examples)
    words = sum(len(e.words) for e in examples)
    fields = sum(label != "O" for e in examples for label in e.labels)
    print(
        f"{len(examples)} pages, {words} words, {fields} in a field, written to {path}"
    )


if __name__ == "__main__":
    main()
