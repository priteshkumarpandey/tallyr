import pandas as pd

from tallyr_eval.baseline.checks import ThreeWayCheck
from tallyr_eval.baseline.matcher import PoMatcher
from tallyr_eval.baseline.rules import BankCheck, DuplicateDetector
from tallyr_eval.baseline.vendor import VendorResolver
from tallyr_synth import Item, SplitData


def run_baseline(split: SplitData, items: list[Item]) -> pd.DataFrame:
    vendors = list(split.vendors)
    resolver = VendorResolver(vendors)
    bank = BankCheck(vendors)
    matcher = PoMatcher(list(split.orders), items)
    check = ThreeWayCheck(list(split.orders), list(split.receipts), items)
    duplicates = DuplicateDetector()
    rows: list[dict[str, object]] = []
    for key, labeled in enumerate(split.invoices):
        invoice = labeled.invoice
        vendor = resolver.resolve(
            invoice.vendor_name, invoice.bank_routing, invoice.bank_account
        )
        pos = matcher.match(invoice, vendor)
        reasons: list[str] = []
        if vendor is None:
            reasons.append("unknown_vendor")
        else:
            if bank.changed(invoice, vendor):
                reasons.append("bank_change")
            duplicate = duplicates.observe(invoice, vendor, pos)
            if duplicate:
                reasons.append(duplicate)
        if not pos:
            reasons.append("no_match")
        else:
            when = invoice.invoice_date
            if check.missing_receipt(pos, when):
                reasons.append("missing_grn")
            if check.price_exception(invoice, pos):
                reasons.append("price_mismatch")
            if check.quantity_exception(invoice, pos, when):
                reasons.append("quantity_mismatch")
        if not reasons:
            check.record(invoice, pos)
        rows.append(
            {
                "invoice_key": key,
                "pred_vendor_id": vendor,
                "pred_po_ids": pos,
                "flagged": bool(reasons),
                "route": "review" if reasons else "auto",
                "reasons": tuple(reasons),
            }
        )
    return pd.DataFrame(rows)
