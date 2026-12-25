import inspect
import math
import random
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch

from tallyr_extract.layout_data import LayoutExample
from tallyr_extract.render import LABELS

LABEL_ID = {label: i for i, label in enumerate(LABELS)}
IGNORE = -100
MAX_LENGTH = 512


@dataclass(frozen=True)
class Encoded:
    input_ids: list[int]
    attention_mask: list[int]
    bbox: list[list[int]]
    labels: list[int]
    word_ids: list[int | None]


def encode(
    tokenizer: Any, example: LayoutExample, max_length: int = MAX_LENGTH
) -> Encoded:
    """Tokens take the box of their word. Only a word's first token is labeled."""
    if "boxes" in inspect.signature(tokenizer.__call__).parameters:
        # LiLT ships LayoutLMv3's tokenizer, which wants the boxes with the words
        batch = tokenizer(
            list(example.words),
            boxes=[list(box) for box in example.boxes],
            truncation=True,
            max_length=max_length,
        )
    else:
        batch = tokenizer(
            list(example.words),
            is_split_into_words=True,
            truncation=True,
            max_length=max_length,
        )
    word_ids = batch.word_ids()
    bbox, labels, previous = [], [], None
    for word_id in word_ids:
        if word_id is None:
            bbox.append([0, 0, 0, 0])
            labels.append(IGNORE)
        else:
            bbox.append(list(example.boxes[word_id]))
            first = word_id != previous
            labels.append(LABEL_ID[example.labels[word_id]] if first else IGNORE)
        previous = word_id
    return Encoded(
        input_ids=list(batch["input_ids"]),
        attention_mask=list(batch["attention_mask"]),
        bbox=bbox,
        labels=labels,
        word_ids=list(word_ids),
    )


def collate(items: Sequence[Encoded], pad_id: int) -> dict[str, Any]:
    longest = max(len(item.input_ids) for item in items)

    def pad(rows: list[list[Any]], fill: Any) -> list[list[Any]]:
        return [row + [fill] * (longest - len(row)) for row in rows]

    return {
        "input_ids": torch.tensor(pad([i.input_ids for i in items], pad_id)),
        "attention_mask": torch.tensor(pad([i.attention_mask for i in items], 0)),
        "bbox": torch.tensor(pad([i.bbox for i in items], [0, 0, 0, 0])),
        "labels": torch.tensor(pad([i.labels for i in items], IGNORE)),
    }


def _first_tokens(word_ids: list[int | None]) -> list[tuple[int, int]]:
    """(token position, word) for the first token of every word."""
    found, previous = [], None
    for position, word_id in enumerate(word_ids):
        if word_id is not None and word_id != previous:
            found.append((position, word_id))
        previous = word_id
    return found


@torch.no_grad()  # type: ignore[untyped-decorator]
def predict(
    model: Any,
    tokenizer: Any,
    examples: Sequence[LayoutExample],
    device: str,
    batch_size: int = 16,
) -> list[list[str]]:
    """One label per word. Words cut off by the length limit are left outside fields."""
    model.eval()
    results: list[list[str]] = [["O"] * len(example.words) for example in examples]
    present = [i for i, example in enumerate(examples) if example.words]
    for start in range(0, len(present), batch_size):
        index = present[start : start + batch_size]
        chunk = [encode(tokenizer, examples[i]) for i in index]
        batch = collate(chunk, tokenizer.pad_token_id)
        batch.pop("labels")
        inputs = {name: value.to(device) for name, value in batch.items()}
        guesses = model(**inputs).logits.argmax(-1).cpu().tolist()
        for offset, item in enumerate(chunk):
            for position, word in _first_tokens(item.word_ids):
                results[index[offset]][word] = LABELS[guesses[offset][position]]
    return results


def evaluate(
    examples: Sequence[LayoutExample], predictions: Sequence[Sequence[str]]
) -> dict[str, float]:
    gold = [label for e in examples for label in e.labels]
    guess = [label for words in predictions for label in words]
    in_field = [(g, p) for g, p in zip(gold, guess, strict=True) if g != "O"]
    report = {
        "accuracy": sum(g == p for g, p in zip(gold, guess, strict=True)) / len(gold),
        "field_accuracy": sum(g == p for g, p in in_field) / len(in_field),
    }
    for label in LABELS:
        tp = sum(g == label and p == label for g, p in zip(gold, guess, strict=True))
        predicted = sum(p == label for p in guess)
        actual = sum(g == label for g in gold)
        if actual:
            precision = tp / predicted if predicted else 0.0
            recall = tp / actual
            total = precision + recall
            report[f"f1_{label}"] = 2 * precision * recall / total if total else 0.0
    return report


def load_model(source: str, device: str) -> Any:
    from transformers import AutoModelForTokenClassification

    return AutoModelForTokenClassification.from_pretrained(
        source,
        num_labels=len(LABELS),
        id2label=dict(enumerate(LABELS)),
        label2id=LABEL_ID,
    ).to(device)


def train(
    model: Any,
    tokenizer: Any,
    train_examples: Sequence[LayoutExample],
    validation: dict[str, list[LayoutExample]],
    select_on: str,
    out_dir: Path,
    device: str,
    epochs: int = 5,
    batch_size: int = 8,
    lr: float = 5e-5,
    seed: int = 42,
) -> list[dict[str, float]]:
    """Fine-tune and keep the epoch that is best on one validation set."""
    random.seed(seed)
    torch.manual_seed(seed)
    encoded = [encode(tokenizer, e) for e in train_examples if e.words]
    steps_per_epoch = math.ceil(len(encoded) / batch_size)
    total = epochs * steps_per_epoch
    warmup = max(1, total // 10)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer,
        lambda step: min(
            (step + 1) / warmup, max(0.0, (total - step) / max(1, total - warmup))
        ),
    )
    history: list[dict[str, float]] = []
    best = -1.0
    for epoch in range(1, epochs + 1):
        model.train()
        order = list(range(len(encoded)))
        random.shuffle(order)
        started, loss_sum = time.perf_counter(), 0.0
        for start in range(0, len(order), batch_size):
            chunk = [encoded[i] for i in order[start : start + batch_size]]
            batch = {
                name: value.to(device)
                for name, value in collate(chunk, tokenizer.pad_token_id).items()
            }
            with torch.autocast(
                device_type="cuda", dtype=torch.bfloat16, enabled=device == "cuda"
            ):
                loss = model(**batch).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            schedule.step()
            optimizer.zero_grad()
            loss_sum += loss.item()
        row = {"epoch": float(epoch), "loss": loss_sum / steps_per_epoch}
        for name, examples in validation.items():
            scores = evaluate(examples, predict(model, tokenizer, examples, device))
            row[f"{name}_field_accuracy"] = scores["field_accuracy"]
        row["seconds"] = time.perf_counter() - started
        history.append(row)
        print(
            "  ".join(
                f"epoch {int(v)}" if k == "epoch" else f"{k} {v:.4f}"
                for k, v in row.items()
            )
        )
        if row[f"{select_on}_field_accuracy"] > best:
            best = row[f"{select_on}_field_accuracy"]
            model.save_pretrained(out_dir)
            tokenizer.save_pretrained(out_dir)
    return history
