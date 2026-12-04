from tallyr_synth.config import SynthConfig
from tallyr_synth.models import (
    GoodsReceipt,
    LabeledInvoice,
    Problem,
    PurchaseOrder,
    SplitData,
    Vendor,
)
from tallyr_synth.rng import stream_rng

HOLDOUT_SHARE = 0.15
TEMPLATES = {"train": (0, 1, 2, 3), "validation": (0, 1, 2, 3), "test": (4, 5)}


def split_dataset(
    config: SynthConfig,
    vendors: list[Vendor],
    orders: list[PurchaseOrder],
    receipts: list[GoodsReceipt],
    invoices: list[LabeledInvoice],
) -> dict[str, SplitData]:
    rng = stream_rng(config.seed, "splits")
    ids = [vendor.id for vendor in vendors]
    rng.shuffle(ids)
    n = round(len(ids) * HOLDOUT_SHARE)
    members = {
        "test": set(ids[:n]),
        "validation": set(ids[n : 2 * n]),
        "train": set(ids[2 * n :]),
    }
    vendor_of_po = {order.id: order.vendor_id for order in orders}
    splits = {}
    for name, ids_in_split in members.items():
        allowed = TEMPLATES[name]
        splits[name] = SplitData(
            vendors=tuple(
                vendor.model_copy(
                    update={
                        "template_id": vendor.template_id
                        if vendor.template_id in allowed
                        else rng.choice(allowed)
                    }
                )
                for vendor in vendors
                if vendor.id in ids_in_split
            ),
            orders=tuple(o for o in orders if o.vendor_id in ids_in_split),
            receipts=tuple(
                r for r in receipts if vendor_of_po[r.po_id] in ids_in_split
            ),
            invoices=tuple(
                x
                for x in invoices
                if x.invoice.vendor_id in ids_in_split
                and (name == "test" or x.problem is not Problem.NEAR_DUPLICATE)
            ),
        )
    return splits
