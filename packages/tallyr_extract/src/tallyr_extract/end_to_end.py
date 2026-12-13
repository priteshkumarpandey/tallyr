import pandas as pd

from tallyr_eval.baseline import BaselinePipeline, Decision
from tallyr_extract.extract_rules import extract
from tallyr_extract.ocr import OcrPage
from tallyr_synth import Item, SplitData

UNREADABLE = "extraction_failed"


def _row(key: int, source: str, decision: Decision) -> dict[str, object]:
    return {
        "invoice_key": key,
        "source": source,
        "pred_vendor_id": decision.vendor_id,
        "pred_po_ids": decision.po_ids,
        "flagged": bool(decision.reasons),
        "route": decision.route,
        "reasons": decision.reasons,
    }


def run_extracted(
    split: SplitData, items: list[Item], pages: dict[int, OcrPage]
) -> pd.DataFrame:
    """Baseline v2 where the invoices in `pages` come from OCR, the rest as printed."""
    pipeline = BaselinePipeline(
        list(split.vendors),
        list(split.orders),
        list(split.receipts),
        items,
        fuzzy_items=True,
    )
    rows = []
    for key, labeled in enumerate(split.invoices):
        invoice = labeled.invoice
        source = "printed"
        if key in pages:
            source = "extracted"
            built = extract(pages[key].words).to_invoice()
            if built is None:
                # a person enters it as printed, so later invoices see the same history
                pipeline.process(invoice)
                rows.append(_row(key, source, Decision(None, (), (UNREADABLE,))))
                continue
            invoice = built
        rows.append(_row(key, source, pipeline.process(invoice)))
    return pd.DataFrame(rows)
