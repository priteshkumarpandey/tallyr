from itertools import product

from tallyr_synth.config import SynthConfig
from tallyr_synth.models import Item, Vendor
from tallyr_synth.rng import stream_rng

NUM_TEMPLATES = 6

_ROOTS = [
    "Northwind", "Harbor", "Summit", "Ironwood", "Bluepeak",
    "Redfield", "Cedar", "Falcon", "Granite", "Lakeshore",
    "Maple", "Oakridge", "Pinnacle", "Quarry", "Riverton",
    "Stonebridge", "Tidewater", "Union", "Vertex", "Westgate",
]  # fmt: skip
_TRADES = [
    "Industrial Supply", "Tools", "Logistics", "Packaging",
    "Electrical", "Hydraulics", "Office Products", "Fasteners",
    "Chemicals", "Safety Equipment", "Plumbing", "Machinery",
]  # fmt: skip
_SUFFIXES = ["LLC", "Inc", "Corp", "Ltd"]


def generate_vendors(config: SynthConfig, items: list[Item]) -> list[Vendor]:
    names = list(product(_ROOTS, _TRADES, _SUFFIXES))
    if config.n_vendors > len(names):
        raise ValueError(f"n_vendors is limited to {len(names)} by the word lists")
    rng = stream_rng(config.seed, "vendors")
    item_ids = [item.id for item in items]
    low, high = min(20, len(item_ids)), min(80, len(item_ids))
    return [
        Vendor(
            id=f"V-{i:04d}",
            legal_name=f"{root} {trade} {suffix}",
            bank_routing=f"{rng.randrange(10**8):08d}",
            bank_account=f"{rng.randrange(10**10):010d}",
            payment_terms_days=rng.choices([15, 30, 45, 60], [1, 6, 2, 1])[0],
            template_id=rng.randrange(NUM_TEMPLATES),
            item_ids=tuple(sorted(rng.sample(item_ids, rng.randint(low, high)))),
        )
        for i, (root, trade, suffix) in enumerate(
            rng.sample(names, config.n_vendors), start=1
        )
    ]
