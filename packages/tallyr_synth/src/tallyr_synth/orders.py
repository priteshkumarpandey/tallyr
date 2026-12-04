from datetime import date, timedelta
from decimal import Decimal

from tallyr_synth.config import SynthConfig
from tallyr_synth.models import Item, POLine, PurchaseOrder, Vendor
from tallyr_synth.rng import stream_rng

YEAR_START = date(2025, 1, 1)


def generate_purchase_orders(
    config: SynthConfig, vendors: list[Vendor], items: list[Item]
) -> list[PurchaseOrder]:
    rng = stream_rng(config.seed, "orders")
    base = {item.id: item.base_price for item in items}
    agreed: dict[tuple[str, str], Decimal] = {}

    def price(vendor_id: str, item_id: str) -> Decimal:
        if (vendor_id, item_id) not in agreed:
            factor = Decimal(f"{rng.uniform(0.9, 1.1):.4f}")
            agreed[vendor_id, item_id] = (base[item_id] * factor).quantize(
                Decimal("0.01")
            )
        return agreed[vendor_id, item_id]

    orders = []
    for n in range(1, config.n_purchase_orders + 1):
        vendor = rng.choice(vendors)
        n_lines = min(
            rng.choices(range(1, 7), [2, 5, 5, 2, 1, 1])[0], len(vendor.item_ids)
        )
        lines = tuple(
            POLine(
                item_id=item_id,
                quantity=min(200, 1 + int(rng.expovariate(1 / 25))),
                unit_price=price(vendor.id, item_id),
            )
            for item_id in rng.sample(vendor.item_ids, n_lines)
        )
        orders.append(
            PurchaseOrder(
                id=f"PO-{n:06d}",
                vendor_id=vendor.id,
                order_date=YEAR_START + timedelta(days=rng.randrange(365)),
                lines=lines,
            )
        )
    return orders
