from datetime import date
from decimal import Decimal

import pypdfium2 as pdfium
import pytest

from tallyr_core import Invoice, InvoiceLine
from tallyr_extract import LABELS, TEMPLATES, render_invoice
from tallyr_extract.render import MAX_LINES, RenderedInvoice
from tallyr_synth import SynthConfig, build_dataset
from tallyr_synth.vendors import NUM_TEMPLATES

_, SPLITS = build_dataset(SynthConfig(n_vendors=20, n_items=100, n_purchase_orders=500))
INVOICE = next(x.invoice for x in SPLITS["test"].invoices if len(x.invoice.lines) >= 3)
IDS = range(len(TEMPLATES))


def _joined(rendered: RenderedInvoice, label: str) -> str:
    return " ".join(w.text for w in rendered.words if w.label == label)


def test_there_is_one_template_per_template_id() -> None:
    assert len(TEMPLATES) == NUM_TEMPLATES


@pytest.mark.parametrize("template_id", IDS)
def test_header_fields_are_recorded_as_printed(template_id: int) -> None:
    rendered = render_invoice(INVOICE, template_id)
    t = TEMPLATES[template_id]
    assert _joined(rendered, "VENDOR") == INVOICE.vendor_name
    assert _joined(rendered, "NUMBER") == INVOICE.invoice_number
    assert _joined(rendered, "DATE") == INVOICE.invoice_date.strftime(t.date_fmt)
    assert _joined(rendered, "PO") == (INVOICE.po_number or "")
    assert _joined(rendered, "ROUTING") == INVOICE.bank_routing
    assert _joined(rendered, "ACCOUNT") == INVOICE.bank_account
    total = _joined(rendered, "TOTAL").removeprefix(t.symbol).replace(",", "")
    assert Decimal(total) == INVOICE.total.quantize(Decimal("0.01"))


@pytest.mark.parametrize("template_id", IDS)
def test_line_items_are_recorded_in_order(template_id: int) -> None:
    rendered = render_invoice(INVOICE, template_id)
    descriptions = [w for w in rendered.words if w.label == "DESC"]
    expected = " ".join(line.description for line in INVOICE.lines)
    assert " ".join(w.text for w in descriptions) == expected
    assert len([w for w in rendered.words if w.label == "QTY"]) == len(INVOICE.lines)
    assert len([w for w in rendered.words if w.label == "PRICE"]) == len(INVOICE.lines)


@pytest.mark.parametrize("template_id", IDS)
def test_recorded_words_are_inside_the_page_and_use_known_labels(
    template_id: int,
) -> None:
    rendered = render_invoice(INVOICE, template_id)
    width, height = rendered.page
    for word in rendered.words:
        x0, y0, x1, y1 = word.box
        assert 0 <= x0 < x1 <= width
        assert 0 <= y0 < y1 <= height
        assert word.label in LABELS


@pytest.mark.parametrize("template_id", IDS)
def test_pdf_text_contains_every_recorded_word(template_id: int) -> None:
    rendered = render_invoice(INVOICE, template_id)
    page = pdfium.PdfDocument(rendered.pdf)[0]
    text = page.get_textpage().get_text_range()
    assert rendered.pdf.startswith(b"%PDF")
    assert all(word.text in text for word in rendered.words)


def test_rendering_is_reproducible() -> None:
    assert render_invoice(INVOICE, 2) == render_invoice(INVOICE, 2)


def test_missing_optional_fields_are_left_out() -> None:
    bare = INVOICE.model_copy(
        update={
            "po_number": None,
            "vendor_name": None,
            "bank_routing": None,
            "bank_account": None,
        }
    )
    labels = {w.label for w in render_invoice(bare, 0).words}
    assert not labels & {"PO", "VENDOR", "ROUTING", "ACCOUNT"}


def test_held_out_templates_use_unseen_label_wording() -> None:
    train = {text for t in TEMPLATES[:4] for text in t.labels.values()}
    test = {text for t in TEMPLATES[4:] for text in t.labels.values()}
    assert not train & test


def test_too_many_lines_are_refused() -> None:
    line = InvoiceLine(description="Bolt", quantity=Decimal(1), unit_price=Decimal(1))
    big = Invoice(
        invoice_number="X-1",
        vendor_id="V-1",
        invoice_date=date(2025, 1, 1),
        currency="USD",
        lines=[line] * (MAX_LINES + 1),
    )
    with pytest.raises(ValueError):
        render_invoice(big, 0)


def test_headers_follow_the_column_order() -> None:
    assert TEMPLATES[1].headers["desc"] == "Item"
    assert TEMPLATES[3].headers["qty"] == "Units"
    assert TEMPLATES[4].headers["price"] == "Cost"
