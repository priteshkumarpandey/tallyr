from collections import Counter
from datetime import date

from tallyr_synth import (
    GoodsReceipt,
    PurchaseOrder,
    SynthConfig,
    generate_items,
    generate_purchase_orders,
    generate_receipts,
    generate_vendors,
)

CONFIG = SynthConfig(n_vendors=20, n_items=100, n_purchase_orders=500)


def _orders() -> list[PurchaseOrder]:
    items = generate_items(CONFIG)
    vendors = generate_vendors(CONFIG, items)
    return generate_purchase_orders(CONFIG, vendors, items)


def _received(receipts: list[GoodsReceipt]) -> Counter[tuple[str, str]]:
    totals: Counter[tuple[str, str]] = Counter()
    for receipt in receipts:
        for line in receipt.lines:
            totals[receipt.po_id, line.item_id] += line.quantity
    return totals


def test_orders_are_reproducible() -> None:
    assert _orders() == _orders()


def test_orders_are_valid() -> None:
    items = generate_items(CONFIG)
    vendors = {v.id: v for v in generate_vendors(CONFIG, items)}
    orders = _orders()
    assert len(orders) == 500
    assert len({order.id for order in orders}) == 500
    for order in orders:
        assert date(2025, 1, 1) <= order.order_date <= date(2025, 12, 31)
        assert 1 <= len(order.lines) <= 6
        for line in order.lines:
            assert line.item_id in vendors[order.vendor_id].item_ids
            assert 1 <= line.quantity <= 200
            assert line.unit_price > 0


def test_agreed_price_is_stable_per_vendor_and_item() -> None:
    prices: dict[tuple[str, str], object] = {}
    for order in _orders():
        for line in order.lines:
            key = (order.vendor_id, line.item_id)
            assert prices.setdefault(key, line.unit_price) == line.unit_price


def test_receipts_are_reproducible() -> None:
    orders = _orders()
    assert generate_receipts(CONFIG, orders) == generate_receipts(CONFIG, orders)


def test_receipts_never_exceed_ordered_quantity() -> None:
    orders = _orders()
    ordered = {(o.id, line.item_id): line.quantity for o in orders for line in o.lines}
    received = _received(generate_receipts(CONFIG, orders))
    assert received
    assert all(qty <= ordered[key] for key, qty in received.items())


def test_receipts_come_after_the_order() -> None:
    orders = _orders()
    order_dates = {order.id: order.order_date for order in orders}
    for receipt in generate_receipts(CONFIG, orders):
        assert receipt.received_date > order_dates[receipt.po_id]


def test_about_seventy_percent_of_orders_are_fully_received() -> None:
    orders = _orders()
    received = _received(generate_receipts(CONFIG, orders))
    full = sum(
        all(received[o.id, line.item_id] == line.quantity for line in o.lines)
        for o in orders
    )
    assert 0.6 < full / len(orders) < 0.8
