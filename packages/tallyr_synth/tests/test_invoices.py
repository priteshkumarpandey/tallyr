from collections import Counter
from decimal import Decimal

from tallyr_synth import (
    SynthConfig,
    generate_invoices,
    generate_items,
    generate_purchase_orders,
    generate_receipts,
    generate_vendors,
)

CONFIG = SynthConfig(n_vendors=20, n_items=100, n_purchase_orders=500)
ITEMS = generate_items(CONFIG)
VENDORS = generate_vendors(CONFIG, ITEMS)
ORDERS = generate_purchase_orders(CONFIG, VENDORS, ITEMS)
RECEIPTS = generate_receipts(CONFIG, ORDERS)
INVOICES = generate_invoices(CONFIG, VENDORS, ITEMS, ORDERS, RECEIPTS)
RECEIPT_BY_ID = {receipt.id: receipt for receipt in RECEIPTS}


def test_invoices_are_reproducible() -> None:
    assert generate_invoices(CONFIG, VENDORS, ITEMS, ORDERS, RECEIPTS) == INVOICES


def test_every_receipt_is_invoiced_exactly_once() -> None:
    counts = Counter(grn for inv in INVOICES for grn in inv.grn_ids)
    assert set(counts) == set(RECEIPT_BY_ID)
    assert set(counts.values()) == {1}


def test_invoice_totals_match_receipts_at_po_prices() -> None:
    prices = {
        (order.id, line.item_id): line.unit_price
        for order in ORDERS
        for line in order.lines
    }
    for labeled in INVOICES:
        expected = sum(
            (
                line.quantity * prices[RECEIPT_BY_ID[grn].po_id, line.item_id]
                for grn in labeled.grn_ids
                for line in RECEIPT_BY_ID[grn].lines
            ),
            Decimal(0),
        )
        assert labeled.invoice.total == expected


def test_invoice_numbers_are_unique_per_vendor() -> None:
    keys = {(inv.invoice.vendor_id, inv.invoice.invoice_number) for inv in INVOICES}
    assert len(keys) == len(INVOICES)


def test_invoice_follows_delivery_within_ten_days() -> None:
    for labeled in INVOICES:
        latest = max(RECEIPT_BY_ID[grn].received_date for grn in labeled.grn_ids)
        assert 0 <= (labeled.invoice.invoice_date - latest).days <= 10


def test_multi_po_invoices_stay_within_one_vendor() -> None:
    vendor_of = {order.id: order.vendor_id for order in ORDERS}
    multi = [inv for inv in INVOICES if len(inv.po_ids) == 2]
    assert multi
    for labeled in multi:
        assert len(labeled.grn_ids) == 2
        assert {vendor_of[po] for po in labeled.po_ids} == {labeled.invoice.vendor_id}


def test_about_ninety_percent_carry_a_po_reference() -> None:
    with_ref = [inv for inv in INVOICES if inv.invoice.po_number is not None]
    assert 0.82 < len(with_ref) / len(INVOICES) < 0.97
    for labeled in with_ref:
        assert labeled.invoice.po_number == ", ".join(labeled.po_ids)


def test_invoices_carry_vendor_name_and_bank_details() -> None:
    by_id = {vendor.id: vendor for vendor in VENDORS}
    for labeled in INVOICES:
        invoice = labeled.invoice
        vendor = by_id[invoice.vendor_id]
        assert invoice.vendor_name == vendor.legal_name
        assert invoice.bank_routing == vendor.bank_routing
        assert invoice.bank_account == vendor.bank_account
