from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from tallyr_synth.catalog import generate_items
from tallyr_synth.config import SynthConfig
from tallyr_synth.hard import harden_split
from tallyr_synth.invoices import generate_invoices
from tallyr_synth.models import (
    GoodsReceipt,
    Item,
    LabeledInvoice,
    PurchaseOrder,
    SplitData,
    Vendor,
)
from tallyr_synth.orders import generate_purchase_orders
from tallyr_synth.problems import inject_problems
from tallyr_synth.receipts import generate_receipts
from tallyr_synth.splits import split_dataset
from tallyr_synth.vendors import generate_vendors

_TABLES = ("vendors", "orders", "receipts", "invoices")


def build_dataset(config: SynthConfig) -> tuple[list[Item], dict[str, SplitData]]:
    items = generate_items(config)
    vendors = generate_vendors(config, items)
    orders = generate_purchase_orders(config, vendors, items)
    receipts = generate_receipts(config, orders)
    clean = generate_invoices(config, vendors, items, orders, receipts)
    invoices = inject_problems(config, vendors, items, orders, receipts, clean)
    splits = split_dataset(config, vendors, orders, receipts, invoices)
    for name in ("validation", "test"):
        splits[f"{name}_hard"] = harden_split(config, name, splits[name])
    return items, splits


def _write(path: Path, rows: Iterable[BaseModel]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for row in rows:
            file.write(row.model_dump_json() + "\n")


def _read[T: BaseModel](path: Path, model: type[T]) -> list[T]:
    with path.open(encoding="utf-8") as file:
        return [model.model_validate_json(line) for line in file]


def write_dataset(
    out_dir: Path, items: list[Item], splits: dict[str, SplitData]
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write(out_dir / "items.jsonl", items)
    for name, split in splits.items():
        folder = out_dir / name
        folder.mkdir(exist_ok=True)
        for table in _TABLES:
            _write(folder / f"{table}.jsonl", getattr(split, table))


def read_items(out_dir: Path) -> list[Item]:
    return _read(out_dir / "items.jsonl", Item)


def read_split(out_dir: Path, name: str) -> SplitData:
    folder = out_dir / name
    return SplitData(
        vendors=tuple(_read(folder / "vendors.jsonl", Vendor)),
        orders=tuple(_read(folder / "orders.jsonl", PurchaseOrder)),
        receipts=tuple(_read(folder / "receipts.jsonl", GoodsReceipt)),
        invoices=tuple(_read(folder / "invoices.jsonl", LabeledInvoice)),
    )
