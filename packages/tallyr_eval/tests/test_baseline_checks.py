from datetime import date
from decimal import Decimal

from tallyr_core import Invoice, InvoiceLine
from tallyr_eval.baseline import ItemResolver, PoMatcher, ThreeWayCheck, VendorResolver
from tallyr_synth import (
    GoodsReceipt,
    Item,
    POLine,
    Problem,
    PurchaseOrder,
    ReceiptLine,
    SynthConfig,
    build_dataset,
)

ITEMS = [Item(id="I1", description="Bolt", unit="box", base_price=Decimal(1))]
ORDERS = [
    PurchaseOrder(
        id=po_id,
        vendor_id="V1",
        order_date=date(2025, 1, 10),
        lines=(POLine(item_id="I1", quantity=10, unit_price=Decimal("2.00")),),
    )
    for po_id in ("PO-1", "PO-2")
]
RECEIPTS = [
    GoodsReceipt(
        id="GRN-1",
        po_id="PO-1",
        received_date=date(2025, 2, 1),
        lines=(ReceiptLine(item_id="I1", quantity=10),),
    )
]
ON = date(2025, 3, 1)


def _check() -> ThreeWayCheck:
    return ThreeWayCheck(ORDERS, RECEIPTS, ItemResolver(ITEMS))


def _invoice(qty: int = 10, price: str = "2.00", name: str = "Bolt") -> Invoice:
    return Invoice(
        invoice_number="X-1",
        vendor_id="ignored",
        invoice_date=ON,
        currency="USD",
        lines=[
            InvoiceLine(
                description=name, quantity=Decimal(qty), unit_price=Decimal(price)
            )
        ],
    )


def test_missing_receipt_needs_a_receipt_dated_by_the_invoice() -> None:
    check = _check()
    assert not check.missing_receipt(("PO-1",), ON)
    assert check.missing_receipt(("PO-2",), ON)
    assert check.missing_receipt(("PO-1",), date(2025, 1, 15))


def test_price_exception_uses_the_two_percent_tolerance() -> None:
    check = _check()
    assert not check.price_exception(_invoice(price="2.03"), ("PO-1",))
    assert check.price_exception(_invoice(price="2.10"), ("PO-1",))
    assert check.price_exception(_invoice(name="Mystery"), ("PO-1",))


def test_quantity_exception_compares_with_received_quantity() -> None:
    check = _check()
    assert not check.quantity_exception(_invoice(qty=10), ("PO-1",), ON)
    assert check.quantity_exception(_invoice(qty=11), ("PO-1",), ON)
    assert check.quantity_exception(_invoice(qty=10), ("PO-2",), ON)


def test_a_recorded_invoice_uses_up_the_receipt() -> None:
    check = _check()
    invoice = _invoice(qty=10)
    assert not check.quantity_exception(invoice, ("PO-1",), ON)
    check.record(invoice, ("PO-1",))
    assert check.quantity_exception(invoice, ("PO-1",), ON)


def test_checks_on_generated_data_behave_as_designed() -> None:
    items, splits = build_dataset(
        SynthConfig(n_vendors=40, n_items=200, n_purchase_orders=3000)
    )
    test = splits["test"]
    resolver = VendorResolver(list(test.vendors))
    resolver_items = ItemResolver(items)
    matcher = PoMatcher(list(test.orders), resolver_items)
    check = ThreeWayCheck(list(test.orders), list(test.receipts), resolver_items)
    seen = set()
    for labeled in test.invoices:
        invoice = labeled.invoice
        if invoice.po_number is None:
            continue
        vendor = resolver.resolve(
            invoice.vendor_name, invoice.bank_routing, invoice.bank_account
        )
        pos = matcher.match(invoice, vendor)
        when = invoice.invoice_date
        missing = check.missing_receipt(pos, when)
        price = check.price_exception(invoice, pos)
        quantity = check.quantity_exception(invoice, pos, when)
        if labeled.problem is None:
            assert not (missing or price or quantity)
            check.record(invoice, pos)
        elif labeled.problem is Problem.MISSING_GRN:
            assert missing
        elif labeled.problem is Problem.PRICE_MISMATCH:
            assert price
        seen.add(labeled.problem)
    assert {None, Problem.MISSING_GRN, Problem.PRICE_MISMATCH} <= seen
