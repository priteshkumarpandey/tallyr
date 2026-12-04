from decimal import Decimal

from tallyr_eval.baseline import ItemResolver
from tallyr_synth import Item


def _item(item_id: str, description: str) -> Item:
    return Item(id=item_id, description=description, unit="box", base_price=Decimal(1))


ITEMS = [
    _item("I1", "Hex bolt, 8 mm, heavy duty"),
    _item("I2", "Hex bolt, 12 mm, heavy duty"),
]


def test_exact_lookup_works_without_fuzzy_matching() -> None:
    resolver = ItemResolver(ITEMS)
    assert resolver.resolve("Hex bolt, 8 mm, heavy duty") == "I1"
    assert resolver.resolve("Hex bolt, 8 mm, heavy dutty") is None


def test_fuzzy_matching_repairs_a_typo() -> None:
    resolver = ItemResolver(ITEMS, fuzzy=True)
    assert resolver.resolve("Hex bolt, 8 mm, heavy dutty") == "I1"
    assert resolver.resolve("Hex blt, 12 mm, heavy duty") == "I2"


def test_fuzzy_matching_rejects_unrelated_text() -> None:
    assert ItemResolver(ITEMS, fuzzy=True).resolve("Mystery part") is None
