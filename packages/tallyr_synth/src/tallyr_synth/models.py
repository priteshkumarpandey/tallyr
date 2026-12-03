from decimal import Decimal

from tallyr_core.schemas import Frozen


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
