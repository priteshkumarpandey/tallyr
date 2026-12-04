from collections import Counter
from decimal import Decimal

from tallyr_synth import (
    LabeledInvoice,
    Problem,
    SynthConfig,
    generate_invoices,
    generate_items,
    generate_purchase_orders,
    generate_receipts,
    generate_vendors,
    inject_problems,
)

CONFIG = SynthConfig(n_vendors=40, n_items=200, n_purchase_orders=3000)
ITEMS = generate_items(CONFIG)
VENDORS = generate_vendors(CONFIG, ITEMS)
ORDERS = generate_purchase_orders(CONFIG, VENDORS, ITEMS)
RECEIPTS = generate_receipts(CONFIG, ORDERS)
CLEAN = generate_invoices(CONFIG, VENDORS, ITEMS, ORDERS, RECEIPTS)
ALL = inject_problems(CONFIG, VENDORS, ITEMS, ORDERS, RECEIPTS, CLEAN)
CLEAN_BY_KEY = {(x.invoice.vendor_id, x.invoice.invoice_number): x for x in CLEAN}


def _of(problem: Problem) -> list[LabeledInvoice]:
    cases = [x for x in ALL if x.problem is problem]
    assert cases
    return cases


def _original(labeled: LabeledInvoice) -> LabeledInvoice:
    number = labeled.duplicate_of or labeled.invoice.invoice_number
    return CLEAN_BY_KEY[labeled.invoice.vendor_id, number]


def test_injection_is_reproducible() -> None:
    again = inject_problems(CONFIG, VENDORS, ITEMS, ORDERS, RECEIPTS, CLEAN)
    assert again == ALL


def test_problem_counts_follow_the_config_rates() -> None:
    counts = Counter(x.problem for x in ALL)
    for name, rate in CONFIG.problem_rates.model_dump().items():
        assert counts[Problem(name)] == round(rate * len(CLEAN))


def test_invoices_are_ordered_by_date() -> None:
    dates = [x.invoice.invoice_date for x in ALL]
    assert dates == sorted(dates)


def test_price_mismatch_exceeds_tolerance_on_one_or_two_lines() -> None:
    for labeled in _of(Problem.PRICE_MISMATCH):
        pairs = list(
            zip(_original(labeled).invoice.lines, labeled.invoice.lines, strict=True)
        )
        changed = [(before, after) for before, after in pairs if before != after]
        assert 1 <= len(changed) <= 2
        for before, after in changed:
            assert after.quantity == before.quantity
            assert after.unit_price > before.unit_price * Decimal("1.02")


def test_quantity_mismatch_raises_exactly_one_line() -> None:
    for labeled in _of(Problem.QUANTITY_MISMATCH):
        pairs = list(
            zip(_original(labeled).invoice.lines, labeled.invoice.lines, strict=True)
        )
        changed = [(before, after) for before, after in pairs if before != after]
        assert len(changed) == 1
        before, after = changed[0]
        assert after.quantity > before.quantity
        assert after.unit_price == before.unit_price


def test_missing_grn_invoices_point_at_unreceived_orders() -> None:
    received = {receipt.po_id for receipt in RECEIPTS}
    cases = _of(Problem.MISSING_GRN)
    assert len({x.po_ids for x in cases}) == len(cases)
    for labeled in cases:
        assert labeled.grn_ids == ()
        assert len(labeled.po_ids) == 1
        assert labeled.po_ids[0] not in received


def test_exact_duplicate_repeats_the_original() -> None:
    for labeled in _of(Problem.EXACT_DUPLICATE):
        original = _original(labeled)
        assert labeled.invoice == original.invoice
        assert labeled.po_ids == original.po_ids
        assert labeled.grn_ids == original.grn_ids


def test_near_duplicate_changes_only_number_and_date() -> None:
    for labeled in _of(Problem.NEAR_DUPLICATE):
        invoice, source = labeled.invoice, _original(labeled).invoice
        assert (invoice.vendor_id, invoice.invoice_number) not in CLEAN_BY_KEY
        assert 0 <= (invoice.invoice_date - source.invoice_date).days <= 3
        restored = invoice.model_copy(
            update={
                "invoice_number": source.invoice_number,
                "invoice_date": source.invoice_date,
            }
        )
        assert restored == source


def test_bank_change_swaps_only_the_bank_details() -> None:
    for labeled in _of(Problem.BANK_CHANGE):
        invoice, source = labeled.invoice, _original(labeled).invoice
        assert invoice.bank_account != source.bank_account
        restored = invoice.model_copy(
            update={
                "bank_routing": source.bank_routing,
                "bank_account": source.bank_account,
            }
        )
        assert restored == source


def test_vendor_name_variant_changes_only_the_name() -> None:
    for labeled in _of(Problem.VENDOR_NAME_VARIANT):
        invoice, source = labeled.invoice, _original(labeled).invoice
        assert invoice.vendor_name != source.vendor_name
        restored = invoice.model_copy(update={"vendor_name": source.vendor_name})
        assert restored == source


def test_only_exact_duplicates_share_an_invoice_number() -> None:
    keys = Counter((x.invoice.vendor_id, x.invoice.invoice_number) for x in ALL)
    exact = {
        (x.invoice.vendor_id, x.invoice.invoice_number)
        for x in _of(Problem.EXACT_DUPLICATE)
    }
    assert {key for key, n in keys.items() if n > 1} == exact
