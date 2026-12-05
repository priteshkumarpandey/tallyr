import pandas as pd

from tallyr_eval.baseline.pipeline import BaselinePipeline
from tallyr_synth import Item, SplitData


def run_baseline(
    split: SplitData, items: list[Item], fuzzy_items: bool = False
) -> pd.DataFrame:
    pipeline = BaselinePipeline(
        list(split.vendors),
        list(split.orders),
        list(split.receipts),
        items,
        fuzzy_items,
    )
    rows: list[dict[str, object]] = []
    for key, labeled in enumerate(split.invoices):
        decision = pipeline.process(labeled.invoice)
        rows.append(
            {
                "invoice_key": key,
                "pred_vendor_id": decision.vendor_id,
                "pred_po_ids": decision.po_ids,
                "flagged": bool(decision.reasons),
                "route": decision.route,
                "reasons": decision.reasons,
            }
        )
    return pd.DataFrame(rows)
