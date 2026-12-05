from dataclasses import dataclass
from typing import Literal

A4 = (595.28, 841.89)
LETTER = (612.0, 792.0)


@dataclass(frozen=True)
class Template:
    page: tuple[float, float]
    font: str
    bold: str
    size: float
    vendor_side: Literal["left", "right"]
    bank_at: Literal["header", "footer"]
    labels: dict[str, str]
    columns: tuple[str, ...]
    headers: dict[str, str]
    date_fmt: str
    thousands: bool
    symbol: str
    rules: bool


def _template(
    page: tuple[float, float],
    font: str,
    size: float,
    vendor_side: Literal["left", "right"],
    bank_at: Literal["header", "footer"],
    labels: list[str],
    columns: str,
    headers: list[str],
    date_fmt: str,
    thousands: bool,
    symbol: str,
    rules: bool,
) -> Template:
    bold = {"Helvetica": "Helvetica-Bold", "Times-Roman": "Times-Bold"}.get(
        font, "Courier-Bold"
    )
    keys = ("number", "date", "po", "total", "routing", "account")
    return Template(
        page,
        font,
        bold,
        size,
        vendor_side,
        bank_at,
        dict(zip(keys, labels, strict=True)),
        tuple(columns.split()),
        dict(zip(columns.split(), headers, strict=True)),
        date_fmt,
        thousands,
        symbol,
        rules,
    )


TEMPLATES = (
    _template(A4, "Helvetica", 10, "left", "header",
        ["Invoice No:", "Date:", "PO Number:", "Total Due:", "Routing:", "Account:"],
        "desc qty price amount", ["Description", "Qty", "Unit Price", "Amount"],
        "%Y-%m-%d", True, "$", True),
    _template(LETTER, "Times-Roman", 11, "right", "footer",
        ["Invoice #", "Invoice Date", "Purchase Order", "Total", "Bank Routing",
         "Account Number"],
        "qty desc price amount", ["Quantity", "Item", "Price", "Total"],
        "%d/%m/%Y", False, "$", False),
    _template(A4, "Courier", 9, "left", "footer",
        ["INVOICE:", "DATE:", "PO:", "TOTAL:", "RTN:", "ACCT:"],
        "desc qty price amount", ["ITEM", "QTY", "PRICE", "EXT"],
        "%d.%m.%Y", True, "", False),
    _template(LETTER, "Helvetica", 10.5, "right", "header",
        ["Inv. Number", "Dated", "Your PO", "Amount Due", "Routing No.",
         "Account No."],
        "desc price qty amount", ["Details", "Rate", "Units", "Line Total"],
        "%b %d, %Y", True, "US$", True),
    _template(A4, "Times-Roman", 10.5, "left", "footer",
        ["Ref #", "Issued", "Customer PO", "Amount Payable", "ABA", "A/C No."],
        "qty desc price amount", ["Units", "Product", "Cost", "Subtotal"],
        "%d %B %Y", False, "$", True),
    _template(LETTER, "Courier", 10, "right", "header",
        ["DOC NO", "ISSUED", "BUYER REF", "BALANCE", "SORT CODE", "ACC NUM"],
        "desc qty price amount", ["DESCRIPTION OF GOODS", "N", "EACH", "VALUE"],
        "%m-%d-%Y", True, "$", False),
)  # fmt: skip
