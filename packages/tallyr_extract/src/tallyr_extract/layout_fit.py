import argparse
from pathlib import Path

import torch

from tallyr_extract.layout_data import read_examples
from tallyr_extract.layout_train import load_model, train

BASE = "SCUT-DLVCLab/lilt-roberta-en-base"


def main() -> None:
    from transformers import AutoTokenizer

    parser = argparse.ArgumentParser(
        prog="tallyr_extract.layout_fit", description="Fine-tune LiLT to label fields"
    )
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--layout", type=Path, default=Path("data/layout"))
    parser.add_argument("--out", type=Path, default=Path("models/lilt-invoice"))
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=5e-5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--limit", type=int, help="train on the first N pages only")
    args = parser.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(args.base, add_prefix_space=True)
    model = load_model(args.base, device)
    examples = read_examples(args.layout / "train.jsonl")[: args.limit]
    validation = {
        level: read_examples(args.layout / f"validation_{level}.jsonl")
        for level in ("clean", "light", "heavy")
    }
    print(f"training on {len(examples)} pages, device {device}")
    train(
        model,
        tokenizer,
        examples,
        validation,
        select_on="heavy",
        out_dir=args.out,
        device=device,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
