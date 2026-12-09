import argparse
import statistics
from pathlib import Path

from tallyr_extract.extract_rules import _lines, _rows, _skew, extract
from tallyr_extract.extract_run import ENGINE
from tallyr_extract.ocr import OcrWord, cache_path, read_cache


def _show(title: str, groups: list[list[OcrWord]]) -> None:
    print(title)
    for group in groups:
        y = statistics.mean((w.box[1] + w.box[3]) / 2 for w in group)
        print(f"y={y:6.0f}  " + " | ".join(w.text for w in group))


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tallyr_extract.extract_dump",
        description="Show the rows and lines the extractor sees for one cached page",
    )
    parser.add_argument("--key", type=int, required=True)
    parser.add_argument("--split", default="validation")
    parser.add_argument("--level", default="heavy")
    parser.add_argument("--engine", default=ENGINE)
    parser.add_argument("--out", type=Path, default=Path("data/ocr"))
    args = parser.parse_args()
    path = cache_path(args.out, args.engine, args.split, args.level)
    words = [w for w in read_cache(path)[args.key].words if w.text.strip()]
    height = statistics.median(w.box[3] - w.box[1] for w in words)
    skew = _skew(words, height)
    print(f"{len(words)} words, median height {height:.1f}, skew {skew:.4f}")
    _show("rows (table and total)", _rows(words, height, skew))
    _show("lines (header)", _lines(words, height, skew))
    print(extract(words))


if __name__ == "__main__":
    main()
