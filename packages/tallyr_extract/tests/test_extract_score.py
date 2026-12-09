from datetime import date
from decimal import Decimal

from tallyr_core import Invoice, InvoiceLine
from tallyr_extract.extract_rules import ExtractedLine, Extraction
from tallyr_extract.extract_score import (
    FIELDS,
    field_matches,
    lines_match_closely,
    score_extraction,
)

INVOICE = Invoice(
    invoice_number="INV-000123",
    vendor_id="V-1",
    vendor_name="Harbor Tools Inc",
    po_number="PO-000009",
    bank_routing="11111111",
    bank_account="2222222222",
    invoice_date=date(2025, 3, 1),
    currency="USD",
    lines=[
        InvoiceLine(
            description="Bolt", quantity=Decimal(2), unit_price=Decimal("3.50")
        ),
    ],
)
PERFECT = Extraction(
    vendor_name="Harbor Tools Inc",
    invoice_number="INV-000123",
    invoice_date=date(2025, 3, 1),
    po_number="PO-000009",
    bank_routing="11111111",
    bank_account="2222222222",
    total=Decimal("7.00"),
    lines=(
        ExtractedLine(
            description="Bolt", quantity=Decimal(2), unit_price=Decimal("3.5")
        ),
    ),
)


def test_a_perfect_extraction_scores_one_everywhere() -> None:
    report = score_extraction([INVOICE], [PERFECT])
    assert all(
        report[name] == 1.0 for name in (*FIELDS, "lines_fuzzy", "document", "usable")
    )


def test_one_wrong_field_only_lowers_that_field_and_the_document_rate() -> None:
    wrong = PERFECT.model_copy(update={"invoice_number": "INV-000124"})
    report = score_extraction([INVOICE, INVOICE], [PERFECT, wrong])
    assert report["invoice_number"] == 0.5
    assert report["document"] == 0.5
    assert report["total"] == 1.0


def test_a_missing_optional_field_matches_when_the_invoice_has_none() -> None:
    bare = INVOICE.model_copy(update={"po_number": None})
    unread = PERFECT.model_copy(update={"po_number": None})
    assert field_matches("po_number", unread, bare)
    assert not field_matches("po_number", PERFECT, bare)


def test_lines_must_match_in_description_quantity_and_price() -> None:
    other = ExtractedLine(description="Bolt", quantity=None, unit_price=Decimal("3.50"))
    wrong = PERFECT.model_copy(update={"lines": (other,)})
    assert not field_matches("lines", wrong, INVOICE)
    assert field_matches("lines", PERFECT, INVOICE)


def _with_description(text: str) -> Extraction:
    line = ExtractedLine(
        description=text, quantity=Decimal(2), unit_price=Decimal("3.5")
    )
    return PERFECT.model_copy(update={"lines": (line,)})


def test_a_description_that_differs_a_lot_is_not_close() -> None:
    report = score_extraction([INVOICE], [_with_description("Nut")])
    assert report["lines_fuzzy"] == 0.0
    assert report["usable"] == 0.0


def test_a_wrong_quantity_is_never_close() -> None:
    line = ExtractedLine(description="Bolt", quantity=None, unit_price=Decimal("3.5"))
    wrong = PERFECT.model_copy(update={"lines": (line,)})
    assert not lines_match_closely(wrong, INVOICE)


def test_close_descriptions_count_when_quantity_and_price_are_right() -> None:
    truth = INVOICE.model_copy(
        update={
            "lines": [
                InvoiceLine(
                    description="Cleaning solvent, 40 mm, heavy duty",
                    quantity=Decimal(2),
                    unit_price=Decimal("3.50"),
                )
            ]
        }
    )
    got = _with_description("Cleaning.solvent, 40 mm, heavy.duty")
    report = score_extraction([truth], [got])
    assert report["lines"] == 0.0
    assert report["lines_fuzzy"] == 1.0
    assert report["usable"] == 1.0
    assert report["document"] == 0.0
