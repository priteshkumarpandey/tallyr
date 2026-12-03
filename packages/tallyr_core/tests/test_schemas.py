from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tallyr_core import Invoice, InvoiceLine


def test_invoice_total_sums_line_amounts() -> None:
    invoice = Invoice(
        invoice_number="INV-001",
        vendor_id="V-100",
        invoice_date=date(2026, 1, 15),
        currency="USD",
        lines=[
            InvoiceLine(
                description="Widget", quantity=Decimal(10), unit_price=Decimal("2.50")
            ),
            InvoiceLine(
                description="Gadget", quantity=Decimal(2), unit_price=Decimal("7.25")
            ),
        ],
    )
    assert invoice.total == Decimal("39.50")


def test_line_rejects_non_positive_quantity() -> None:
    with pytest.raises(ValidationError):
        InvoiceLine(description="Widget", quantity=Decimal(0), unit_price=Decimal(1))
