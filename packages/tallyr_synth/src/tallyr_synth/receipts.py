from datetime import timedelta

from tallyr_synth.config import SynthConfig
from tallyr_synth.models import GoodsReceipt, PurchaseOrder, ReceiptLine
from tallyr_synth.rng import stream_rng


def generate_receipts(
    config: SynthConfig, orders: list[PurchaseOrder]
) -> list[GoodsReceipt]:
    rng = stream_rng(config.seed, "receipts")
    shares = [config.full_receipt_share, config.partial_receipt_share]
    shares.append(1 - sum(shares))
    receipts: list[GoodsReceipt] = []
    for order in orders:
        kind = rng.choices(["full", "partial", "none"], shares)[0]
        if kind == "none":
            continue
        if kind == "full":
            parts = [{line.item_id: line.quantity for line in order.lines}]
        else:
            total = {
                line.item_id: int(line.quantity * rng.uniform(0.3, 0.9))
                for line in order.lines
            }
            parts = [total]
            if rng.random() < 0.5:
                first = {k: rng.randint(0, v) for k, v in total.items()}
                parts = [first, {k: total[k] - first[k] for k in total}]
        received = order.order_date
        for part in parts:
            lines = tuple(
                ReceiptLine(item_id=k, quantity=v) for k, v in part.items() if v
            )
            if not lines:
                continue
            received += timedelta(days=rng.randint(3, 30))
            receipts.append(
                GoodsReceipt(
                    id=f"GRN-{len(receipts) + 1:06d}",
                    po_id=order.id,
                    received_date=received,
                    lines=lines,
                )
            )
    return receipts
