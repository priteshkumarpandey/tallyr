import random
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

import pytest

from tallyr_core import Invoice, InvoiceLine
from tallyr_extract import render_invoice
from tallyr_extract.extract_rules import ExtractedLine, _money, extract
from tallyr_extract.ocr import OcrWord
from tallyr_extract.scan import transform_box
from tallyr_synth import SynthConfig, build_dataset

_, SPLITS = build_dataset(
    SynthConfig(n_vendors=40, n_items=200, n_purchase_orders=3000)
)
POOL = [x.invoice for x in SPLITS["train"].invoices[:10]]
SCALE = 150 / 72
UNSEEN_DATE_TEMPLATE = 5


def _ocr(invoice: Invoice, template_id: int, angle: float = 0.0) -> list[OcrWord]:
    rendered = render_invoice(invoice, template_id)
    size = (round(rendered.page[0] * SCALE), round(rendered.page[1] * SCALE))
    words = []
    for word in rendered.words:
        x0, y0, x1, y1 = (v * SCALE for v in word.box)
        box = transform_box((x0, y0, x1, y1), angle, size)
        words.append(OcrWord(text=word.text, box=box, confidence=1.0))
    return words


def _lines(
    lines: Sequence[ExtractedLine] | Sequence[InvoiceLine],
) -> list[tuple[str, Decimal | None, Decimal | None]]:
    return [(x.description, x.quantity, x.unit_price) for x in lines]


def _invoice(description: str, quantity: int, price: str) -> Invoice:
    return Invoice(
        invoice_number="INV-000123",
        vendor_id="V-1",
        vendor_name="Harbor Tools Inc",
        bank_routing="11111111",
        bank_account="2222222222",
        invoice_date=date(2025, 3, 1),
        currency="USD",
        lines=[
            InvoiceLine(
                description=description,
                quantity=Decimal(quantity),
                unit_price=Decimal(price),
            )
        ],
    )


@pytest.mark.parametrize("angle", [0.0, 1.5, -1.5])
@pytest.mark.parametrize("template_id", range(6))
def test_every_field_is_read_from_printed_words(template_id: int, angle: float) -> None:
    for invoice in POOL:
        got = extract(_ocr(invoice, template_id, angle))
        assert got.vendor_name == invoice.vendor_name
        assert got.invoice_number == invoice.invoice_number
        assert got.po_number == invoice.po_number
        assert got.bank_routing == invoice.bank_routing
        assert got.bank_account == invoice.bank_account
        assert got.total == invoice.total.quantize(Decimal("0.01"))
        assert _lines(got.lines) == _lines(invoice.lines)
        if template_id == UNSEEN_DATE_TEMPLATE:
            assert got.invoice_date is None
        else:
            assert got.invoice_date == invoice.invoice_date


def test_reading_survives_jittered_boxes() -> None:
    rng = random.Random(1)
    for template_id in range(5):
        for invoice in POOL[:5]:
            words = []
            for w in _ocr(invoice, template_id, 1.0):
                x0, y0, x1, y1 = w.box
                height = (y1 - y0) * rng.uniform(0.55, 0.9)
                mid = (y0 + y1) / 2 + rng.uniform(-0.1, 0.1) * (y1 - y0)
                box = (x0, mid - height / 2, x1, mid + height / 2)
                words.append(OcrWord(text=w.text, box=box, confidence=1.0))
            got = extract(words)
            assert got.invoice_number == invoice.invoice_number
            assert got.total == invoice.total.quantize(Decimal("0.01"))
            assert _lines(got.lines) == _lines(invoice.lines)


@pytest.mark.parametrize("template_id", range(5))
def test_a_quantity_equal_to_a_number_in_the_description_is_still_found(
    template_id: int,
) -> None:
    invoice = _invoice("Hex bolt, 8 mm, heavy duty", 8, "2.50")
    got = extract(_ocr(invoice, template_id))
    assert _lines(got.lines) == _lines(invoice.lines)


@pytest.mark.parametrize("template_id", range(5))
def test_a_lost_quantity_is_recovered_from_amount_and_price(
    template_id: int,
) -> None:
    invoice = _invoice("Washer, 10 mm, bulk", 12, "1.25")
    rendered = _ocr(invoice, template_id)
    qty_word = next(w for w in rendered if w.text == "12")
    words = [w for w in rendered if w is not qty_word]
    got = extract(words)
    assert got.lines[0].quantity == Decimal(12)
    assert got.lines[0].unit_price == Decimal("1.25")
    assert got.lines[0].description == "Washer, 10 mm, bulk"


def test_a_misread_amount_leaves_the_quantity_unknown() -> None:
    invoice = _invoice("Washer, 10 mm, bulk", 12, "1.25")
    words = [
        w.model_copy(update={"text": "$15.01"}) if w.text == "$15.00" else w
        for w in _ocr(invoice, 0)
    ]
    got = extract(words)
    assert got.lines[0].quantity is None
    assert got.to_invoice() is None


def test_a_complete_extraction_converts_to_an_invoice() -> None:
    invoice = _invoice("Washer, 10 mm, bulk", 12, "1.25")
    built = extract(_ocr(invoice, 3)).to_invoice()
    assert built is not None
    assert built.model_copy(update={"vendor_id": "V-1"}) == invoice


def test_an_extraction_without_a_date_cannot_become_an_invoice() -> None:
    invoice = _invoice("Washer, 10 mm, bulk", 12, "1.25")
    assert extract(_ocr(invoice, UNSEEN_DATE_TEMPLATE)).to_invoice() is None


def test_no_words_give_an_empty_extraction() -> None:
    got = extract([])
    assert got.lines == ()
    assert got.invoice_number is None
    assert got.to_invoice() is None


@pytest.mark.parametrize("template_id", range(5))
def test_a_quantity_with_stray_punctuation_is_still_read(template_id: int) -> None:
    invoice = _invoice("Washer, 10 mm, bulk", 12, "1.25")
    words = [
        w.model_copy(update={"text": "12."}) if w.text == "12" else w
        for w in _ocr(invoice, template_id)
    ]
    got = extract(words)
    assert got.lines[0].quantity == Decimal(12)
    assert got.lines[0].description == "Washer, 10 mm, bulk"


def _word(text: str, x: float, y: float) -> OcrWord:
    return OcrWord(text=text, box=(x, y - 11, x + 12 * len(text), y + 11), confidence=1)


def _row(texts: list[str], x: float, y: float) -> list[OcrWord]:
    words, cursor = [], x
    for text in texts:
        words.append(_word(text, cursor, y))
        cursor += 12 * len(text) + 10
    return words


def _staggered_header_page() -> list[OcrWord]:
    # Left block rows and right block rows sit 12.5 px apart, like template 3
    words = _row(["Inv.", "Number", "INV-004556"], 100, 124)
    words += _row(["Ironwood", "Tools", "LLC"], 700, 124)
    words += _row(["Dated", "Jan", "17,", "2025"], 100, 162)
    words += _row(["Routing", "No.", "66069249"], 700, 174.5)
    words += _row(["Your", "PO", "PO-018759"], 100, 187)
    words += _row(["Account", "No.", "2902599824"], 700, 199.5)
    words += _row(["Details", "Rate", "Units", "Line", "Total"], 100, 443)
    words += _row(["Washer,", "10", "mm,", "bulk"], 100, 483)
    words += _row(["US$1.25"], 700, 483) + _row(["12"], 900, 483)
    words += _row(["US$15.00"], 1000, 483)
    words += _row(["Amount", "Due", "US$15.00"], 800, 526)
    return words


def test_staggered_header_blocks_do_not_mix_their_words() -> None:
    got = extract(_staggered_header_page())
    assert got.invoice_date == date(2025, 1, 17)
    assert got.po_number == "PO-018759"
    assert got.invoice_number == "INV-004556"
    assert got.vendor_name == "Ironwood Tools LLC"
    assert got.bank_routing == "66069249"
    assert got.bank_account == "2902599824"
    assert got.total == Decimal("15.00")


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("$11.05", "11.05"),
        ("11:05", "11.05"),
        ("4,36", "4.36"),
        ("$53.79.", "53.79"),
        ("S13.44", "13.44"),
        ("US$8.57.", "8.57"),
        ("$5.074.70", "5074.70"),
        ("$5,074.70", "5074.70"),
        ("$1061.:50", "1061.50"),
        ("2,494:92", "2494.92"),
        ("US$1,927.80", "1927.80"),
    ],
)
def test_money_is_read_through_ocr_punctuation_errors(text: str, value: str) -> None:
    assert _money(text) == Decimal(value)


@pytest.mark.parametrize(
    "text",
    ["8", "12", "2025/4091", "06.01.2025", "01-09-2025", "S8.1F", "PO-001817", "Jan"],
)
def test_other_tokens_are_not_money(text: str) -> None:
    assert _money(text) is None


@pytest.mark.parametrize("template_id", range(5))
def test_a_line_with_a_comma_decimal_amount_is_still_a_line(template_id: int) -> None:
    invoice = _invoice("Washer, 10 mm, bulk", 12, "1.25")
    words = [
        w.model_copy(update={"text": "$15,00"}) if w.text == "$15.00" else w
        for w in _ocr(invoice, template_id)
    ]
    got = extract(words)
    assert _lines(got.lines) == _lines(invoice.lines)
