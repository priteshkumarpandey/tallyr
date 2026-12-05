from dataclasses import dataclass

from tallyr_core import Invoice
from tallyr_eval.baseline.checks import ThreeWayCheck
from tallyr_eval.baseline.items import ItemResolver
from tallyr_eval.baseline.matcher import PoMatcher
from tallyr_eval.baseline.rules import BankCheck, DuplicateDetector
from tallyr_eval.baseline.vendor import VendorResolver
from tallyr_synth import GoodsReceipt, Item, PurchaseOrder, Vendor


@dataclass(frozen=True)
class Decision:
    vendor_id: str | None
    po_ids: tuple[str, ...]
    reasons: tuple[str, ...]

    @property
    def route(self) -> str:
        return "review" if self.reasons else "auto"


class BaselinePipeline:
    def __init__(
        self,
        vendors: list[Vendor],
        orders: list[PurchaseOrder],
        receipts: list[GoodsReceipt],
        items: list[Item],
        fuzzy_items: bool = False,
    ) -> None:
        item_resolver = ItemResolver(items, fuzzy_items)
        self._resolver = VendorResolver(vendors)
        self._bank = BankCheck(vendors)
        self._matcher = PoMatcher(orders, item_resolver)
        self._check = ThreeWayCheck(orders, receipts, item_resolver)
        self._duplicates = DuplicateDetector()

    def process(self, invoice: Invoice) -> Decision:
        vendor = self._resolver.resolve(
            invoice.vendor_name, invoice.bank_routing, invoice.bank_account
        )
        pos = self._matcher.match(invoice, vendor)
        reasons: list[str] = []
        if vendor is None:
            reasons.append("unknown_vendor")
        else:
            if self._bank.changed(invoice, vendor):
                reasons.append("bank_change")
            duplicate = self._duplicates.observe(invoice, vendor, pos)
            if duplicate:
                reasons.append(duplicate)
        if not pos:
            reasons.append("no_match")
        else:
            when = invoice.invoice_date
            if self._check.missing_receipt(pos, when):
                reasons.append("missing_grn")
            if self._check.price_exception(invoice, pos):
                reasons.append("price_mismatch")
            if self._check.quantity_exception(invoice, pos, when):
                reasons.append("quantity_mismatch")
        if not reasons:
            self._check.record(invoice, pos)
        return Decision(vendor, pos, tuple(reasons))
