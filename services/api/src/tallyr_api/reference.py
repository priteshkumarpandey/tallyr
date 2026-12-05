import os
from dataclasses import dataclass
from pathlib import Path

from tallyr_synth import (
    GoodsReceipt,
    Item,
    PurchaseOrder,
    Vendor,
    read_items,
    read_split,
)


@dataclass(frozen=True)
class Reference:
    vendors: list[Vendor]
    orders: list[PurchaseOrder]
    receipts: list[GoodsReceipt]
    items: list[Item]


def load_reference(data_dir: Path | None = None, split: str | None = None) -> Reference:
    folder = data_dir or Path(os.environ.get("TALLYR_DATA_DIR", "data/synthetic"))
    data = read_split(folder, split or os.environ.get("TALLYR_SPLIT", "test"))
    return Reference(
        list(data.vendors), list(data.orders), list(data.receipts), read_items(folder)
    )
