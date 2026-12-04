from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class InvoiceLine(Frozen):
    description: str
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)

    @property
    def amount(self) -> Decimal:
        return self.quantity * self.unit_price


class Invoice(Frozen):
    invoice_number: str
    vendor_id: str
    vendor_name: str | None = None
    bank_routing: str | None = None
    bank_account: str | None = None
    po_number: str | None = None
    invoice_date: date
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    lines: list[InvoiceLine] = Field(min_length=1)

    @property
    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), Decimal(0))
