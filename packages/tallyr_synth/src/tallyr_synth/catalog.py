from decimal import Decimal
from itertools import product

from tallyr_synth.config import SynthConfig
from tallyr_synth.models import Item
from tallyr_synth.rng import stream_rng

_UNITS = {
    "Hex bolt": "box",
    "Washer": "box",
    "Machine screw": "box",
    "Cable tie": "pack",
    "Copper pipe": "m",
    "Steel bracket": "each",
    "Safety gloves": "pair",
    "Safety goggles": "each",
    "Printer paper": "ream",
    "Toner cartridge": "each",
    "LED panel": "each",
    "Pallet wrap": "roll",
    "Packing tape": "roll",
    "Lubricant": "litre",
    "Cleaning solvent": "litre",
    "Extension cord": "each",
    "Pipe fitting": "each",
    "Hydraulic hose": "m",
    "Ball bearing": "each",
    "Air filter": "each",
}
_SIZES = ["6", "8", "10", "12", "16", "20", "25", "32", "40", "50"]
_GRADES = [
    "light", "standard", "heavy duty", "industrial", "marine",
    "stainless", "galvanised", "premium", "economy", "bulk",
]  # fmt: skip


def generate_items(config: SynthConfig) -> list[Item]:
    combos = list(product(_UNITS, _SIZES, _GRADES))
    if config.n_items > len(combos):
        raise ValueError(f"n_items is limited to {len(combos)} by the word lists")
    rng = stream_rng(config.seed, "items")
    picked = rng.sample(combos, config.n_items)
    return [
        Item(
            id=f"ITEM-{i:05d}",
            description=f"{noun}, {size} mm, {grade}",
            unit=_UNITS[noun],
            base_price=Decimal(f"{max(0.5, rng.lognormvariate(3.0, 1.0)):.2f}"),
        )
        for i, (noun, size, grade) in enumerate(picked, start=1)
    ]
