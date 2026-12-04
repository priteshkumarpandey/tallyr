from datetime import date
from decimal import Decimal

from tallyr_core.schemas import Frozen, Invoice


class Item(Frozen):
    id: str
    description: str
    unit: str
    base_price: Decimal


class Vendor(Frozen):
    id: str
    legal_name: str
    bank_routing: str
    bank_account: str
    payment_terms_days: int
    template_id: int
    item_ids: tuple[str, ...]


class POLine(Frozen):
    item_id: str
    quantity: int
    unit_price: Decimal


class PurchaseOrder(Frozen):
    id: str
    vendor_id: str
    order_date: date
    lines: tuple[POLine, ...]


class ReceiptLine(Frozen):
    item_id: str
    quantity: int


class GoodsReceipt(Frozen):
    id: str
    po_id: str
    received_date: date
    lines: tuple[ReceiptLine, ...]


class LabeledInvoice(Frozen):
    invoice: Invoice
    po_ids: tuple[str, ...]
    grn_ids: tuple[str, ...]
