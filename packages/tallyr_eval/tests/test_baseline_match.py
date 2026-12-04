from datetime import date
from decimal import Decimal

from tallyr_core import Invoice, InvoiceLine
from tallyr_eval.baseline import ItemResolver, PoMatcher, VendorResolver
from tallyr_synth import Item, POLine, PurchaseOrder, SynthConfig, build_dataset

ITEMS = [
    Item(id="I1", description="Bolt", unit="box", base_price=Decimal(1)),
    Item(id="I2", description="Nut", unit="box", base_price=Decimal(1)),
]


def _po(
    po_id: str, vendor_id: str, when: date, *lines: tuple[str, int, str]
) -> PurchaseOrder:
    return PurchaseOrder(
        id=po_id,
        vendor_id=vendor_id,
        order_date=when,
        lines=tuple(
            POLine(item_id=item, quantity=qty, unit_price=Decimal(price))
            for item, qty, price in lines
        ),
    )


JAN = date(2025, 1, 12)
ORDERS = [
    _po("PO-1", "V1", JAN, ("I1", 10, "2.00"), ("I2", 5, "3.00")),
    _po("PO-2", "V1", JAN, ("I1", 10, "2.00")),
    _po("PO-3", "V1", JAN, ("I2", 4, "3.00")),
    _po("PO-4", "V2", JAN, ("I1", 10, "2.00")),
    _po("PO-5", "V1", date(2025, 3, 20), ("I1", 10, "2.00")),
    _po("PO-6", "V3", JAN, ("I1", 10, "2.00")),
    _po("PO-7", "V3", JAN, ("I2", 5, "3.00")),
]
MATCHER = PoMatcher(ORDERS, ItemResolver(ITEMS))


def _invoice(*lines: tuple[str, int, str], ref: str | None = None) -> Invoice:
    return Invoice(
        invoice_number="X-1",
        vendor_id="ignored",
        po_number=ref,
        invoice_date=date(2025, 3, 1),
        currency="USD",
        lines=[
            InvoiceLine(
                description=name, quantity=Decimal(qty), unit_price=Decimal(price)
            )
            for name, qty, price in lines
        ],
    )


def test_cited_pos_are_returned_sorted() -> None:
    invoice = _invoice(("Bolt", 10, "2.00"), ref="PO-3, PO-1")
    assert MATCHER.match(invoice, "V1") == ("PO-1", "PO-3")


def test_a_foreign_cited_po_falls_back_to_search() -> None:
    invoice = _invoice(("Bolt", 10, "2.00"), ref="PO-4")
    assert MATCHER.match(invoice, "V1") == ("PO-2",)


def test_search_requires_every_invoiced_item_on_the_po() -> None:
    invoice = _invoice(("Bolt", 10, "2.00"), ("Nut", 5, "3.00"))
    assert MATCHER.match(invoice, "V1") == ("PO-1",)


def test_a_pair_is_tried_only_when_no_single_po_fits() -> None:
    invoice = _invoice(("Bolt", 10, "2.00"), ("Nut", 5, "3.00"))
    assert MATCHER.match(invoice, "V3") == ("PO-6", "PO-7")


def test_unresolved_vendor_or_unknown_item_gives_no_match() -> None:
    assert MATCHER.match(_invoice(("Bolt", 10, "2.00")), None) == ()
    assert MATCHER.match(_invoice(("Mystery", 1, "1.00")), "V1") == ()


def test_cited_pos_are_matched_exactly_on_generated_data() -> None:
    items, splits = build_dataset(
        SynthConfig(n_vendors=40, n_items=200, n_purchase_orders=3000)
    )
    test = splits["test"]
    resolver = VendorResolver(list(test.vendors))
    matcher = PoMatcher(list(test.orders), ItemResolver(items))
    cited = [x for x in test.invoices if x.invoice.po_number is not None]
    assert cited
    for labeled in cited:
        invoice = labeled.invoice
        vendor = resolver.resolve(
            invoice.vendor_name, invoice.bank_routing, invoice.bank_account
        )
        assert matcher.match(invoice, vendor) == tuple(sorted(labeled.po_ids))
