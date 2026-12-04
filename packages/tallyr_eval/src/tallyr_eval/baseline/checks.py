from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

from tallyr_core import Invoice
from tallyr_eval.baseline.items import ItemResolver
from tallyr_synth import GoodsReceipt, PurchaseOrder

TOLERANCE = Decimal("0.02")


class ThreeWayCheck:
    def __init__(
        self,
        orders: list[PurchaseOrder],
        receipts: list[GoodsReceipt],
        items: ItemResolver,
        tolerance: Decimal = TOLERANCE,
    ) -> None:
        self._orders = {order.id: order for order in orders}
        self._items = items
        self._receipts: defaultdict[str, list[GoodsReceipt]] = defaultdict(list)
        for receipt in receipts:
            self._receipts[receipt.po_id].append(receipt)
        self._invoiced: defaultdict[str, Counter[str]] = defaultdict(Counter)
        self._tolerance = tolerance

    def _item(self, description: str) -> str:
        return self._items.resolve(description) or description

    def _prices(self, po_ids: tuple[str, ...]) -> dict[str, Decimal]:
        return {
            line.item_id: line.unit_price
            for po in po_ids
            for line in self._orders[po].lines
        }

    def _remaining(self, po_ids: tuple[str, ...], as_of: date) -> Counter[str]:
        left: Counter[str] = Counter()
        for po in po_ids:
            for receipt in self._receipts[po]:
                if receipt.received_date <= as_of:
                    left.update({line.item_id: line.quantity for line in receipt.lines})
            left.subtract(self._invoiced[po])
        return left

    def missing_receipt(self, po_ids: tuple[str, ...], as_of: date) -> bool:
        return any(
            all(receipt.received_date > as_of for receipt in self._receipts[po])
            for po in po_ids
        )

    def price_exception(self, invoice: Invoice, po_ids: tuple[str, ...]) -> bool:
        prices = self._prices(po_ids)
        for line in invoice.lines:
            price = prices.get(self._item(line.description))
            if price is None or abs(line.unit_price - price) > price * self._tolerance:
                return True
        return False

    def quantity_exception(
        self, invoice: Invoice, po_ids: tuple[str, ...], as_of: date
    ) -> bool:
        left = self._remaining(po_ids, as_of)
        return any(
            line.quantity
            > Decimal(left[self._item(line.description)]) * (1 + self._tolerance)
            for line in invoice.lines
        )

    def record(self, invoice: Invoice, po_ids: tuple[str, ...]) -> None:
        for line in invoice.lines:
            item = self._item(line.description)
            owner = next((po for po in po_ids if item in self._prices((po,))), None)
            if owner:
                self._invoiced[owner][item] += int(line.quantity)
