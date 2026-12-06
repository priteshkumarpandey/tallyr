import argparse
import time
from pathlib import Path

from tallyr_extract.dataset import read_words
from tallyr_extract.doctr_engine import DoctrEngine
from tallyr_extract.ocr import run_ocr
from tallyr_extract.ocr_score import score
from tallyr_extract.scan import LEVELS


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tallyr_extract.ocr_run", description="Run and score OCR on rendered PDFs"
    )
    parser.add_argument("--split", default="validation")
    parser.add_argument("--levels", nargs="+", choices=LEVELS, default=list(LEVELS))
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--rendered", type=Path, default=Path("data/rendered"))
    parser.add_argument("--out", type=Path, default=Path("data/ocr"))
    args = parser.parse_args()
    engine = DoctrEngine()
    print(f"engine {engine.name} on {engine.device}")
    truth = read_words(args.rendered / args.split)
    for level in args.levels:
        start = time.perf_counter()
        pages = run_ocr(engine, args.rendered, args.out, args.split, level, args.limit)
        seconds = time.perf_counter() - start
        print(f"\n{level}: {len(pages)} pages, {seconds:.0f}s this run")
        report = score([p for p in truth if p.key in pages], pages, level)
        print(f"{'label':<9}{'words':>7}{'found':>8}{'exact':>8}{'similarity':>12}")
        for label, row in sorted(report.items(), key=lambda item: item[0] == "ALL"):
            print(
                f"{label:<9}{row['words']:>7.0f}{row['found']:>8.3f}"
                f"{row['exact']:>8.3f}{row['similarity']:>12.3f}"
            )
        precision = report["ALL"]["precision"]
        print(f"precision (OCR words matching a printed word): {precision:.3f}")


if __name__ == "__main__":
    main()
