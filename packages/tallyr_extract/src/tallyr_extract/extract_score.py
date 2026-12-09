from collections.abc import Sequence
from decimal import Decimal

from rapidfuzz import fuzz

from tallyr_core import Invoice, InvoiceLine
from tallyr_extract.extract_rules import ExtractedLine, Extraction

FIELDS = (
    "vendor_name",
    "invoice_number",
    "invoice_date",
    "po_number",
    "bank_routing",
    "bank_account",
    "total",
    "lines",
)
_CENT = Decimal("0.01")
# the same similarity the baseline uses to match an item description
ITEM_CUTOFF = 90


def _lines(
    lines: Sequence[ExtractedLine] | Sequence[InvoiceLine],
) -> list[tuple[str, Decimal | None, Decimal | None]]:
    return [(x.description, x.quantity, x.unit_price) for x in lines]


def field_matches(field: str, got: Extraction, truth: Invoice) -> bool:
    if field == "total":
        return got.total == truth.total.quantize(_CENT)
    if field == "lines":
        return _lines(got.lines) == _lines(truth.lines)
    return bool(getattr(got, field) == getattr(truth, field))


def lines_match_closely(got: Extraction, truth: Invoice) -> bool:
    """Right count, exact quantities and prices, descriptions within the cutoff."""
    if len(got.lines) != len(truth.lines):
        return False
    return all(
        g.quantity == t.quantity
        and g.unit_price == t.unit_price
        and fuzz.ratio(g.description, t.description) >= ITEM_CUTOFF
        for g, t in zip(got.lines, truth.lines, strict=True)
    )


def score_extraction(
    truth: Sequence[Invoice], got: Sequence[Extraction]
) -> dict[str, float]:
    pairs = list(zip(got, truth, strict=True))
    n = len(pairs)
    report = {
        field: sum(field_matches(field, g, t) for g, t in pairs) / n for field in FIELDS
    }
    report["lines_fuzzy"] = sum(lines_match_closely(g, t) for g, t in pairs) / n
    report["document"] = (
        sum(all(field_matches(field, g, t) for field in FIELDS) for g, t in pairs) / n
    )
    others = [field for field in FIELDS if field != "lines"]
    report["usable"] = (
        sum(
            all(field_matches(field, g, t) for field in others)
            and lines_match_closely(g, t)
            for g, t in pairs
        )
        / n
    )
    return report
