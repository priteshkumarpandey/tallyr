from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from random import Random

from tallyr_core import Invoice, InvoiceLine
from tallyr_synth.config import SynthConfig
from tallyr_synth.models import (
    GoodsReceipt,
    Item,
    LabeledInvoice,
    PurchaseOrder,
    Vendor,
)
from tallyr_synth.rng import stream_rng

MULTI_PO_RATE = 0.08
MULTI_PO_WINDOW = timedelta(days=14)
PO_REFERENCE_RATE = 0.9
_NUMBER_STYLES = ["INV-{:06d}", "2025/{:04d}", "A-{:05d}"]

Group = tuple[list[PurchaseOrder], list[GoodsReceipt]]


def format_number(vendor_id: str, n: int) -> str:
    return _NUMBER_STYLES[int(vendor_id[2:]) % len(_NUMBER_STYLES)].format(n)


def _is_full(order: PurchaseOrder, got: list[GoodsReceipt]) -> bool:
    if len(got) != 1:
        return False
    ordered = {line.item_id: line.quantity for line in order.lines}
    return ordered == {line.item_id: line.quantity for line in got[0].lines}


def _groups(
    orders: list[PurchaseOrder], receipts: list[GoodsReceipt], rng: Random
) -> list[Group]:
    by_po: defaultdict[str, list[GoodsReceipt]] = defaultdict(list)
    for receipt in receipts:
        by_po[receipt.po_id].append(receipt)

    def received(order: PurchaseOrder) -> date:
        return by_po[order.id][0].received_date

    groups: list[Group] = []
    full: defaultdict[str, list[PurchaseOrder]] = defaultdict(list)
    for order in orders:
        if _is_full(order, by_po[order.id]):
            full[order.vendor_id].append(order)
        else:
            groups.extend(([order], [receipt]) for receipt in by_po[order.id])

    for vendor_orders in full.values():
        vendor_orders.sort(key=received)
        i = 0
        while i < len(vendor_orders):
            pair = vendor_orders[i : i + 2]
            close = len(pair) == 2 and (
                received(pair[1]) - received(pair[0]) <= MULTI_PO_WINDOW
            )
            take = pair if close and rng.random() < MULTI_PO_RATE else pair[:1]
            groups.append((take, [by_po[order.id][0] for order in take]))
            i += len(take)
    return groups


def generate_invoices(
    config: SynthConfig,
    vendors: list[Vendor],
    items: list[Item],
    orders: list[PurchaseOrder],
    receipts: list[GoodsReceipt],
) -> list[LabeledInvoice]:
    rng = stream_rng(config.seed, "invoices")
    description = {item.id: item.description for item in items}
    vendor_by_id = {vendor.id: vendor for vendor in vendors}

    dated = []
    for group_orders, group_receipts in _groups(orders, receipts, rng):
        latest = max(receipt.received_date for receipt in group_receipts)
        delay = timedelta(days=rng.randint(0, 10))
        dated.append((latest + delay, group_orders, group_receipts))
    dated.sort(key=lambda entry: (entry[0], entry[1][0].id))

    counters: dict[str, int] = {}
    invoices = []
    for invoice_date, group_orders, group_receipts in dated:
        vendor_id = group_orders[0].vendor_id
        vendor = vendor_by_id[vendor_id]
        if vendor_id not in counters:
            counters[vendor_id] = rng.randint(100, 5000)
        counters[vendor_id] += 1
        prices = {
            (order.id, line.item_id): line.unit_price
            for order in group_orders
            for line in order.lines
        }
        po_ids = tuple(order.id for order in group_orders)
        invoices.append(
            LabeledInvoice(
                invoice=Invoice(
                    invoice_number=format_number(vendor_id, counters[vendor_id]),
                    vendor_id=vendor_id,
                    vendor_name=vendor.legal_name,
                    bank_routing=vendor.bank_routing,
                    bank_account=vendor.bank_account,
                    po_number=", ".join(po_ids)
                    if rng.random() < PO_REFERENCE_RATE
                    else None,
                    invoice_date=invoice_date,
                    currency="USD",
                    lines=[
                        InvoiceLine(
                            description=description[line.item_id],
                            quantity=Decimal(line.quantity),
                            unit_price=prices[receipt.po_id, line.item_id],
                        )
                        for receipt in group_receipts
                        for line in receipt.lines
                    ],
                ),
                po_ids=po_ids,
                grn_ids=tuple(receipt.id for receipt in group_receipts),
            )
        )
    return invoices
