import argparse
from pathlib import Path

from tallyr_extract.dataset import write_split
from tallyr_synth import read_split
from tallyr_synth.rng import stream_rng

SPLITS = ("train", "validation", "test", "validation_hard", "test_hard")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tallyr_extract.build", description="Render the dataset as PDFs"
    )
    parser.add_argument("--data", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--out", type=Path, default=Path("data/rendered"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-limit", type=int, default=3000)
    args = parser.parse_args()
    for name in SPLITS:
        split = read_split(args.data, name)
        keys = list(range(len(split.invoices)))
        if name == "train":
            rng = stream_rng(args.seed, "render:train")
            keys = sorted(rng.sample(keys, min(args.train_limit, len(keys))))
        write_split(args.out / name, split, keys)
        print(f"{name}: {len(keys)} PDFs")


if __name__ == "__main__":
    main()
