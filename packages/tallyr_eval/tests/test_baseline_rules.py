from datetime import date
from decimal import Decimal

from tallyr_core import Invoice, InvoiceLine
from tallyr_eval.baseline import BankCheck, DuplicateDetector
from tallyr_synth import Vendor

POS = ("PO-1",)
VENDOR = Vendor(
    id="V1",
    legal_name="Harbor Tools Inc",
    bank_routing="11111111",
    bank_account="1111111111",
    payment_terms_days=30,
    template_id=0,
    item_ids=("ITEM-00001",),
)


def _invoice(
    number: str = "INV-1",
    day: int = 1,
    price: str = "10.00",
    routing: str = "11111111",
    account: str = "1111111111",
) -> Invoice:
    return Invoice(
        invoice_number=number,
        vendor_id="ignored",
        invoice_date=date(2025, 3, day),
        currency="USD",
        bank_routing=routing,
        bank_account=account,
        lines=[
            InvoiceLine(
                description="Bolt", quantity=Decimal(1), unit_price=Decimal(price)
            )
        ],
    )


def test_exact_duplicate_needs_the_same_vendor_and_number() -> None:
    detector = DuplicateDetector()
    assert detector.observe(_invoice(), "V1", POS) is None
    assert detector.observe(_invoice(), "V2", POS) is None
    assert detector.observe(_invoice(), "V1", POS) == "exact_duplicate"


def test_near_duplicate_has_a_new_number_a_close_date_and_the_same_total() -> None:
    detector = DuplicateDetector()
    detector.observe(_invoice(), "V1", POS)
    later = _invoice(number="INV-2", day=4)
    assert detector.observe(later, "V1", POS) == "near_duplicate"


def test_near_duplicate_ignores_far_dates_other_totals_and_unmatched_invoices() -> None:
    cases = [
        (_invoice(number="INV-2", day=10), POS),
        (_invoice(number="INV-2", day=2, price="11.00"), POS),
        (_invoice(number="INV-2", day=2), ()),
    ]
    for later, pos in cases:
        detector = DuplicateDetector()
        detector.observe(_invoice(), "V1", POS)
        assert detector.observe(later, "V1", pos) is None


def test_bank_check_compares_with_the_account_on_file() -> None:
    bank = BankCheck([VENDOR])
    assert not bank.changed(_invoice(), "V1")
    assert bank.changed(_invoice(account="2222222222"), "V1")
    assert bank.changed(_invoice(routing="22222222"), "V1")
