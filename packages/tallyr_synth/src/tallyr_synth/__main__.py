import argparse
from pathlib import Path

from tallyr_synth.config import load_config
from tallyr_synth.dataset import build_dataset, write_dataset


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tallyr_synth", description="Generate the synthetic Tallyr dataset"
    )
    parser.add_argument("--config", type=Path, help="YAML file with overrides")
    parser.add_argument("--out", type=Path, default=Path("data/synthetic"))
    args = parser.parse_args()
    items, splits = build_dataset(load_config(args.config))
    write_dataset(args.out, items, splits)
    for name, split in splits.items():
        print(f"{name}: {len(split.vendors)} vendors, {len(split.invoices)} invoices")


if __name__ == "__main__":
    main()
