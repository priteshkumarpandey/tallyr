from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from itertools import islice
from random import Random

from tallyr_core import Invoice, InvoiceLine
from tallyr_synth.config import SynthConfig
from tallyr_synth.invoices import PO_REFERENCE_RATE, format_number
from tallyr_synth.models import (
    GoodsReceipt,
    Item,
    LabeledInvoice,
    Problem,
    PurchaseOrder,
    Vendor,
)
from tallyr_synth.rng import stream_rng

_CENT = Decimal("0.01")
_SUFFIX_VARIANTS = {
    "LLC": ["L.L.C.", "LLC."],
    "Inc": ["Inc.", "Incorporated"],
    "Corp": ["Corp.", "Corporation"],
    "Ltd": ["Ltd.", "Limited"],
}
Taken = set[tuple[str, str]]


def _flag(
    labeled: LabeledInvoice, problem: Problem, **changes: object
) -> LabeledInvoice:
    invoice = labeled.invoice.model_copy(update=changes)
    return labeled.model_copy(update={"invoice": invoice, "problem": problem})


def _raise_prices(labeled: LabeledInvoice, rng: Random) -> LabeledInvoice:
    lines = list(labeled.invoice.lines)
    for i in rng.sample(range(len(lines)), min(rng.randint(1, 2), len(lines))):
        factor = Decimal(f"{rng.uniform(1.05, 1.30):.4f}")
        price = (lines[i].unit_price * factor).quantize(_CENT)
        lines[i] = lines[i].model_copy(update={"unit_price": price})
    return _flag(labeled, Problem.PRICE_MISMATCH, lines=lines)


def _inflate_quantity(labeled: LabeledInvoice, rng: Random) -> LabeledInvoice:
    lines = list(labeled.invoice.lines)
    i = rng.randrange(len(lines))
    ordered = int(lines[i].quantity)
    raised = max(ordered + 1, round(ordered * rng.uniform(1.05, 1.5)))
    lines[i] = lines[i].model_copy(update={"quantity": Decimal(raised)})
    return _flag(labeled, Problem.QUANTITY_MISMATCH, lines=lines)


def _change_bank(labeled: LabeledInvoice, rng: Random) -> LabeledInvoice:
    return _flag(
        labeled,
        Problem.BANK_CHANGE,
        bank_routing=f"{rng.randrange(10**8):08d}",
        bank_account=f"{rng.randrange(10**10):010d}",
    )


def _respell(labeled: LabeledInvoice, legal_name: str, rng: Random) -> LabeledInvoice:
    stem, suffix = legal_name.rsplit(" ", 1)
    name = f"{stem} {rng.choice(_SUFFIX_VARIANTS[suffix])}"
    if rng.random() < 0.3:
        name = name.upper()
    return _flag(labeled, Problem.VENDOR_NAME_VARIANT, vendor_name=name)


def _tweak_number(vendor_id: str, number: str, taken: Taken, rng: Random) -> str:
    digits = [i for i, char in enumerate(number) if char.isdigit()]
    while True:
        i = rng.choice(digits)
        new = rng.choice("0123456789".replace(number[i], ""))
        candidate = number[:i] + new + number[i + 1 :]
        if (vendor_id, candidate) not in taken:
            taken.add((vendor_id, candidate))
            return candidate


def _duplicate(
    labeled: LabeledInvoice, problem: Problem, taken: Taken, rng: Random
) -> LabeledInvoice:
    invoice = labeled.invoice
    if problem is Problem.NEAR_DUPLICATE:
        invoice = invoice.model_copy(
            update={
                "invoice_number": _tweak_number(
                    invoice.vendor_id, invoice.invoice_number, taken, rng
                ),
                "invoice_date": invoice.invoice_date
                + timedelta(days=rng.randint(0, 3)),
            }
        )
    return labeled.model_copy(
        update={
            "invoice": invoice,
            "problem": problem,
            "duplicate_of": labeled.invoice.invoice_number,
        }
    )


def _unreceived_invoices(
    count: int,
    orders: list[PurchaseOrder],
    receipts: list[GoodsReceipt],
    vendor_by_id: dict[str, Vendor],
    description: dict[str, str],
    rng: Random,
) -> list[LabeledInvoice]:
    received = {receipt.po_id for receipt in receipts}
    candidates = [order for order in orders if order.id not in received]
    made: defaultdict[str, int] = defaultdict(int)
    invoices = []
    for order in rng.sample(candidates, count):
        vendor = vendor_by_id[order.vendor_id]
        made[vendor.id] += 1
        invoices.append(
            LabeledInvoice(
                invoice=Invoice(
                    invoice_number=format_number(vendor.id, 9000 + made[vendor.id]),
                    vendor_id=vendor.id,
                    vendor_name=vendor.legal_name,
                    bank_routing=vendor.bank_routing,
                    bank_account=vendor.bank_account,
                    po_number=order.id if rng.random() < PO_REFERENCE_RATE else None,
                    invoice_date=order.order_date + timedelta(days=rng.randint(3, 40)),
                    currency="USD",
                    lines=[
                        InvoiceLine(
                            description=description[line.item_id],
                            quantity=Decimal(line.quantity),
                            unit_price=line.unit_price,
                        )
                        for line in order.lines
                    ],
                ),
                po_ids=(order.id,),
                grn_ids=(),
                problem=Problem.MISSING_GRN,
            )
        )
    return invoices


def inject_problems(
    config: SynthConfig,
    vendors: list[Vendor],
    items: list[Item],
    orders: list[PurchaseOrder],
    receipts: list[GoodsReceipt],
    clean: list[LabeledInvoice],
) -> list[LabeledInvoice]:
    rng = stream_rng(config.seed, "problems")
    vendor_by_id = {vendor.id: vendor for vendor in vendors}
    description = {item.id: item.description for item in items}
    counts = {
        Problem(name): round(rate * len(clean))
        for name, rate in config.problem_rates.model_dump().items()
    }
    missing = _unreceived_invoices(
        counts.pop(Problem.MISSING_GRN),
        orders,
        receipts,
        vendor_by_id,
        description,
        rng,
    )
    taken = {
        (x.invoice.vendor_id, x.invoice.invoice_number) for x in [*clean, *missing]
    }
    picks = iter(rng.sample(range(len(clean)), sum(counts.values())))
    result = list(clean)
    added = list(missing)
    for problem, count in counts.items():
        for idx in islice(picks, count):
            source = clean[idx]
            match problem:
                case Problem.PRICE_MISMATCH:
                    result[idx] = _raise_prices(source, rng)
                case Problem.QUANTITY_MISMATCH:
                    result[idx] = _inflate_quantity(source, rng)
                case Problem.BANK_CHANGE:
                    result[idx] = _change_bank(source, rng)
                case Problem.VENDOR_NAME_VARIANT:
                    legal_name = vendor_by_id[source.invoice.vendor_id].legal_name
                    result[idx] = _respell(source, legal_name, rng)
                case _:
                    added.append(_duplicate(source, problem, taken, rng))
    return sorted(result + added, key=lambda x: x.invoice.invoice_date)
