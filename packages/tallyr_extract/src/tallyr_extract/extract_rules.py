import re
import statistics
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal

from tallyr_core import Invoice, InvoiceLine
from tallyr_core.schemas import Frozen
from tallyr_extract.ocr import OcrWord

# OCR turns the decimal point into , or : and $ into S, so those are accepted
_MONEY = re.compile(r"(?:US\$|\$|S)?(\d[\d.,:]*?)[.,:]+(\d{2})[.,:]?")
_NUMBER = re.compile(r"INV-\d{6}|\d{4}/\d{4}|[A-Z]-\d{5}")
_PO = re.compile(r"PO-\d+")
# Only formats seen in training. A new format such as mm-dd-yyyy stays unread.
_DATES = (
    (re.compile(r"\d{4}-\d{2}-\d{2}"), "%Y-%m-%d"),
    (re.compile(r"\d{2}/\d{2}/\d{4}"), "%d/%m/%Y"),
    (re.compile(r"\d{2}\.\d{2}\.\d{4}"), "%d.%m.%Y"),
)
_WORD_DATES = ("%b %d %Y", "%B %d %Y", "%d %b %Y", "%d %B %Y")


class ExtractedLine(Frozen):
    description: str
    quantity: Decimal | None
    unit_price: Decimal | None


class Extraction(Frozen):
    vendor_name: str | None
    invoice_number: str | None
    invoice_date: date | None
    po_number: str | None
    bank_routing: str | None
    bank_account: str | None
    total: Decimal | None
    lines: tuple[ExtractedLine, ...]

    def to_invoice(self) -> Invoice | None:
        if not (self.invoice_number and self.invoice_date and self.lines):
            return None
        lines = []
        for line in self.lines:
            if line.quantity is None or line.unit_price is None or line.quantity <= 0:
                return None
            lines.append(
                InvoiceLine(
                    description=line.description,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                )
            )
        return Invoice(
            invoice_number=self.invoice_number,
            vendor_id="UNKNOWN",
            vendor_name=self.vendor_name,
            bank_routing=self.bank_routing,
            bank_account=self.bank_account,
            po_number=self.po_number,
            invoice_date=self.invoice_date,
            currency="USD",
            lines=lines,
        )


def _money(text: str) -> Decimal | None:
    found = _MONEY.fullmatch(text)
    if found is None:
        return None
    return Decimal(re.sub(r"[.,:]", "", found.group(1)) + "." + found.group(2))


def _center(word: OcrWord) -> tuple[float, float]:
    return ((word.box[0] + word.box[2]) / 2, (word.box[1] + word.box[3]) / 2)


def _skew(words: Sequence[OcrWord], height: float) -> float:
    centers = [_center(w) for w in words]
    slopes = []
    for i, (x1, y1) in enumerate(centers):
        for x2, y2 in centers[i + 1 :]:
            dx, dy = x2 - x1, y2 - y1
            if 4 * height <= abs(dx) <= 40 * height and abs(dy) < 0.7 * height:
                slopes.append(dy / dx)
    return max(-0.05, min(0.05, statistics.median(slopes))) if slopes else 0.0


def _rows(words: Sequence[OcrWord], height: float, slope: float) -> list[list[OcrWord]]:
    keyed = sorted(
        (_center(w)[1] - slope * _center(w)[0], _center(w)[0], i)
        for i, w in enumerate(words)
    )
    groups: list[list[tuple[float, int]]] = []
    last = None
    for y, x, i in keyed:
        if last is None or y - last > 0.6 * height:
            groups.append([])
        groups[-1].append((x, i))
        last = y
    return [[words[i] for _, i in sorted(group)] for group in groups]


def _lines(
    words: Sequence[OcrWord], height: float, slope: float
) -> list[list[OcrWord]]:
    """Words that follow each other on one text line. Unlike rows, lines never
    bridge two blocks that merely sit at a similar height."""
    lines: list[list[OcrWord]] = []
    for word in sorted(words, key=lambda w: w.box[0]):
        x, y = _center(word)
        y -= slope * x
        best, best_gap = None, 0.5 * height
        for line in lines:
            lx, ly = _center(line[-1])
            gap = abs(y - (ly - slope * lx))
            if word.box[0] - line[-1].box[2] <= 2 * height and gap < best_gap:
                best, best_gap = line, gap
        if best is None:
            lines.append([word])
        else:
            best.append(word)
    return sorted(lines, key=lambda line: (_center(line[0])[1], line[0].box[0]))


def _find_date(texts: list[str]) -> date | None:
    for i, text in enumerate(texts):
        for shape, fmt in _DATES:
            if shape.fullmatch(text):
                try:
                    return datetime.strptime(text, fmt).date()
                except ValueError:
                    pass
        if i + 3 <= len(texts):
            window = " ".join(texts[i : i + 3])
            for fmt in _WORD_DATES:
                try:
                    return datetime.strptime(window, fmt).date()
                except ValueError:
                    pass
    return None


def _line(row: list[OcrWord]) -> ExtractedLine:
    money = [m for w in row if (m := _money(w.text)) is not None]
    first, second = money[-2], money[-1]
    rest = [w for w in row if _money(w.text) is None]
    ints = [
        (i, int(plain))
        for i, w in enumerate(rest)
        if (plain := w.text.strip(".,;:")).isdigit()
    ]
    ends = [(i, q) for i, q in ints if i in (0, len(rest) - 1)]
    index = quantity = price = None
    for i, q in ends + [pair for pair in ints if pair not in ends]:
        if q > 0 and Decimal(q) * first == second:
            index, quantity, price = i, Decimal(q), first
            break
        if q > 0 and Decimal(q) * second == first:
            index, quantity, price = i, Decimal(q), second
            break
    if price is None:
        price, amount = min(first, second), max(first, second)
        if price > 0 and amount % price == 0:
            quantity = amount / price
    text = " ".join(w.text for j, w in enumerate(rest) if j != index)
    return ExtractedLine(description=text, quantity=quantity, unit_price=price)


def extract(words: Sequence[OcrWord]) -> Extraction:
    words = [w for w in words if w.text.strip()]
    empty = Extraction(
        vendor_name=None,
        invoice_number=None,
        invoice_date=None,
        po_number=None,
        bank_routing=None,
        bank_account=None,
        total=None,
        lines=(),
    )
    if not words:
        return empty
    height = statistics.median(w.box[3] - w.box[1] for w in words)
    slope = _skew(words, height)
    rows = _rows(words, height, slope)
    table = [
        i
        for i, row in enumerate(rows)
        if sum(_money(w.text) is not None for w in row) >= 2
    ]
    head_rows = rows[: max((table[0] if table else len(rows)) - 1, 0)]
    head = _lines([w for row in head_rows for w in row], height, slope)
    head_texts = [w.text.strip(",") for line in head for w in line]
    everything = [w.text.strip(",") for row in rows for w in row]

    candidates = [
        line for line in head if not any(ch.isdigit() for w in line for ch in w.text)
    ]
    vendor = max(
        candidates,
        key=lambda line: statistics.mean(w.box[3] - w.box[1] for w in line),
        default=None,
    )
    found_date = next(
        (
            found
            for line in head
            if (found := _find_date([w.text.strip(",") for w in line]))
        ),
        None,
    )
    pos = [t for t in head_texts if _PO.fullmatch(t)]
    amounts = [
        _money(w.text)
        for i, row in enumerate(rows)
        if i > (table[-1] if table else -1)
        for w in row
        if sum(_money(x.text) is not None for x in row) == 1 and _money(w.text)
    ]
    return Extraction(
        vendor_name=" ".join(w.text for w in vendor) if vendor else None,
        invoice_number=next((t for t in head_texts if _NUMBER.fullmatch(t)), None),
        invoice_date=found_date,
        po_number=", ".join(pos) or None,
        bank_routing=next((t for t in everything if re.fullmatch(r"\d{8}", t)), None),
        bank_account=next((t for t in everything if re.fullmatch(r"\d{10}", t)), None),
        total=amounts[-1] if amounts else None,
        lines=tuple(_line(rows[i]) for i in table),
    )
