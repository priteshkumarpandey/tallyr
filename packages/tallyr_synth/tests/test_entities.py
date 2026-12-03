import re
from decimal import Decimal

import pytest

from tallyr_synth import SynthConfig, generate_items, generate_vendors

CONFIG = SynthConfig(n_vendors=20, n_items=100)


def test_items_are_reproducible() -> None:
    assert generate_items(CONFIG) == generate_items(CONFIG)


def test_items_change_with_seed() -> None:
    other = CONFIG.model_copy(update={"seed": 7})
    assert generate_items(CONFIG) != generate_items(other)


def test_items_are_counted_and_unique() -> None:
    items = generate_items(CONFIG)
    assert len(items) == 100
    assert len({item.id for item in items}) == 100
    assert len({item.description for item in items}) == 100


def test_item_prices_have_cent_precision() -> None:
    for item in generate_items(CONFIG):
        assert item.base_price >= Decimal("0.50")
        assert item.base_price == item.base_price.quantize(Decimal("0.01"))


def test_too_many_items_is_rejected() -> None:
    with pytest.raises(ValueError):
        generate_items(SynthConfig(n_items=10_000))


def test_vendors_are_reproducible() -> None:
    items = generate_items(CONFIG)
    assert generate_vendors(CONFIG, items) == generate_vendors(CONFIG, items)


def test_vendor_names_are_unique() -> None:
    vendors = generate_vendors(CONFIG, generate_items(CONFIG))
    assert len(vendors) == 20
    assert len({vendor.legal_name for vendor in vendors}) == 20


def test_vendors_only_sell_catalog_items() -> None:
    items = generate_items(CONFIG)
    catalog = {item.id for item in items}
    for vendor in generate_vendors(CONFIG, items):
        assert vendor.item_ids
        assert set(vendor.item_ids) <= catalog


def test_bank_details_have_expected_format() -> None:
    for vendor in generate_vendors(CONFIG, generate_items(CONFIG)):
        assert re.fullmatch(r"\d{8}", vendor.bank_routing)
        assert re.fullmatch(r"\d{10}", vendor.bank_account)
