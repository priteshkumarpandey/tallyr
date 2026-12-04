import re
from decimal import Decimal
from itertools import combinations

from tallyr_core import Invoice
from tallyr_eval.baseline.items import ItemResolver
from tallyr_synth import PurchaseOrder

_PO_REF = re.compile(r"PO-\d+")


def _items(order: PurchaseOrder) -> set[str]:
    return {line.item_id for line in order.lines}


def _value(orders: tuple[PurchaseOrder, ...]) -> Decimal:
    return sum(
        (line.quantity * line.unit_price for o in orders for line in o.lines),
        Decimal(0),
    )


class PoMatcher:
    def __init__(self, orders: list[PurchaseOrder], items: ItemResolver) -> None:
        self._items = items
        self._by_vendor: dict[str, list[PurchaseOrder]] = {}
        for order in orders:
            self._by_vendor.setdefault(order.vendor_id, []).append(order)

    def match(self, invoice: Invoice, vendor_id: str | None) -> tuple[str, ...]:
        orders = self._by_vendor.get(vendor_id, []) if vendor_id else []
        own = {order.id for order in orders}
        cited = {po for po in _PO_REF.findall(invoice.po_number or "") if po in own}
        if cited:
            return tuple(sorted(cited))
        return self._search(invoice, orders)

    def _search(self, invoice: Invoice, orders: list[PurchaseOrder]) -> tuple[str, ...]:
        known = [self._items.resolve(line.description) for line in invoice.lines]
        wanted = {item for item in known if item is not None}
        if len(wanted) != len(known):
            return ()
        open_orders = [o for o in orders if o.order_date <= invoice.invoice_date]
        groups: list[tuple[PurchaseOrder, ...]] = [
            (o,) for o in open_orders if wanted <= _items(o)
        ]
        if not groups:
            groups = [
                pair
                for pair in combinations(open_orders, 2)
                if wanted <= _items(pair[0]) | _items(pair[1])
                and all(wanted & _items(o) for o in pair)
            ]
        if not groups:
            return ()
        best = min(groups, key=lambda group: abs(_value(group) - invoice.total))
        return tuple(sorted(o.id for o in best))
