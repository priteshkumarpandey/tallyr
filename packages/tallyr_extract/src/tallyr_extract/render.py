from decimal import Decimal
from io import BytesIO
from typing import Literal

from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from tallyr_core import Invoice
from tallyr_core.schemas import Frozen
from tallyr_extract.templates import TEMPLATES, Template

LABELS = (
    "O", "VENDOR", "NUMBER", "DATE", "PO", "ROUTING", "ACCOUNT",
    "TOTAL", "DESC", "QTY", "PRICE", "AMOUNT",
)  # fmt: skip
MARGIN = 48.0
MAX_LINES = 25
_COLUMN_SHARE = {"desc": 0.46, "qty": 0.14, "price": 0.18, "amount": 0.22}
_CENT = Decimal("0.01")


class Word(Frozen):
    text: str
    box: tuple[float, float, float, float]
    label: str


class RenderedInvoice(Frozen):
    pdf: bytes
    words: tuple[Word, ...]
    page: tuple[float, float]
    template_id: int


def _width(text: str, font: str, size: float) -> float:
    return float(stringWidth(text, font, size))


class _Sheet:
    def __init__(self, template: Template) -> None:
        self.t = template
        self.buffer = BytesIO()
        self.canvas = Canvas(self.buffer, pagesize=template.page, invariant=True)
        self.words: list[Word] = []

    def text(
        self,
        x: float,
        y: float,
        value: str,
        label: str = "O",
        bold: bool = False,
        size: float | None = None,
        align: Literal["left", "right"] = "left",
    ) -> float:
        font = self.t.bold if bold else self.t.font
        size = size or self.t.size
        width = _width(value, font, size)
        if align == "right":
            x -= width
        self.canvas.setFont(font, size)
        self.canvas.drawString(x, self.t.page[1] - y, value)
        space = _width(" ", font, size)
        cursor = x
        for word in value.split(" "):
            if word:
                end = cursor + _width(word, font, size)
                box = (cursor, y - 0.8 * size, end, y + 0.2 * size)
                self.words.append(Word(text=word, box=box, label=label))
            cursor += _width(word, font, size) + space
        return x + width

    def pair(
        self,
        x: float,
        y: float,
        key: str,
        value: str,
        label: str,
        align: Literal["left", "right"] = "left",
    ) -> None:
        font, size = self.t.font, self.t.size
        name = self.t.labels[key]
        if align == "right":
            x -= _width(f"{name} {value}", font, size)
        end = self.text(x, y, name)
        self.text(end + _width(" ", font, size), y, value, label)


def _money(value: Decimal, template: Template) -> str:
    number = (
        f"{value.quantize(_CENT):,.2f}"
        if template.thousands
        else (f"{value.quantize(_CENT):.2f}")
    )
    return template.symbol + number


def _quantity(value: Decimal) -> str:
    return str(int(value)) if value == value.to_integral() else f"{value.normalize()}"


def _columns(template: Template) -> dict[str, tuple[float, float]]:
    width = template.page[0] - 2 * MARGIN
    total = sum(_COLUMN_SHARE[name] for name in template.columns)
    spans, left = {}, MARGIN
    for name in template.columns:
        right = left + width * _COLUMN_SHARE[name] / total
        spans[name] = (left, right)
        left = right
    return spans


def render_invoice(invoice: Invoice, template_id: int) -> RenderedInvoice:
    if len(invoice.lines) > MAX_LINES:
        raise ValueError(f"at most {MAX_LINES} lines fit on a page")
    t = TEMPLATES[template_id]
    sheet = _Sheet(t)
    page_w, page_h = t.page
    left, right = MARGIN, page_w - MARGIN
    vendor_align = t.vendor_side
    vendor_x = left if vendor_align == "left" else right
    meta_x = right - 190 if t.vendor_side == "left" else left
    top = MARGIN + 16

    if invoice.vendor_name:
        sheet.text(vendor_x, top, invoice.vendor_name, "VENDOR", True, 14, vendor_align)

    bank = []
    if invoice.bank_routing:
        bank.append(("routing", invoice.bank_routing, "ROUTING"))
    if invoice.bank_account:
        bank.append(("account", invoice.bank_account, "ACCOUNT"))
    if t.bank_at == "header":
        for i, (key, value, label) in enumerate(bank):
            sheet.pair(vendor_x, top + 20 + 14 * i, key, value, label, vendor_align)
    else:
        for i, (key, value, label) in enumerate(bank):
            sheet.pair(
                left, page_h - MARGIN - 14 * (len(bank) - 1 - i), key, value, label
            )

    meta = [("number", invoice.invoice_number, "NUMBER")]
    meta.append(("date", invoice.invoice_date.strftime(t.date_fmt), "DATE"))
    if invoice.po_number:
        meta.append(("po", invoice.po_number, "PO"))
    for i, (key, value, label) in enumerate(meta):
        sheet.pair(meta_x, top + 14 * i, key, value, label)

    spans = _columns(t)
    y = 215.0
    for name in t.columns:
        start, end = spans[name]
        if name == "desc":
            sheet.text(start, y, t.headers[name], bold=True)
        else:
            sheet.text(end - 4, y, t.headers[name], bold=True, align="right")
    if t.rules:
        sheet.canvas.line(left, page_h - y + 12, right, page_h - y + 12)
        sheet.canvas.line(left, page_h - y - 6, right, page_h - y - 6)
    for line in invoice.lines:
        y += t.size * 1.9
        cells = {
            "desc": (line.description, "DESC"),
            "qty": (_quantity(line.quantity), "QTY"),
            "price": (_money(line.unit_price, t), "PRICE"),
            "amount": (_money(line.amount, t), "AMOUNT"),
        }
        for name in t.columns:
            value, label = cells[name]
            start, end = spans[name]
            if name == "desc":
                sheet.text(start, y, value, label)
            else:
                sheet.text(end - 4, y, value, label, align="right")
    y += t.size * 2.4
    sheet.pair(right - 4, y, "total", _money(invoice.total, t), "TOTAL", "right")

    sheet.canvas.showPage()
    sheet.canvas.save()
    return RenderedInvoice(
        pdf=sheet.buffer.getvalue(),
        words=tuple(sheet.words),
        page=t.page,
        template_id=template_id,
    )
