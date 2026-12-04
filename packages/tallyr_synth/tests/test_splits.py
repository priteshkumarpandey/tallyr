from tallyr_synth import (
    Problem,
    SynthConfig,
    generate_invoices,
    generate_items,
    generate_purchase_orders,
    generate_receipts,
    generate_vendors,
    inject_problems,
    split_dataset,
)

CONFIG = SynthConfig(n_vendors=60, n_items=200, n_purchase_orders=4000)
ITEMS = generate_items(CONFIG)
VENDORS = generate_vendors(CONFIG, ITEMS)
ORDERS = generate_purchase_orders(CONFIG, VENDORS, ITEMS)
RECEIPTS = generate_receipts(CONFIG, ORDERS)
CLEAN = generate_invoices(CONFIG, VENDORS, ITEMS, ORDERS, RECEIPTS)
ALL = inject_problems(CONFIG, VENDORS, ITEMS, ORDERS, RECEIPTS, CLEAN)
SPLITS = split_dataset(CONFIG, VENDORS, ORDERS, RECEIPTS, ALL)


def _vendor_ids(name: str) -> set[str]:
    return {vendor.id for vendor in SPLITS[name].vendors}


def test_split_is_reproducible() -> None:
    assert split_dataset(CONFIG, VENDORS, ORDERS, RECEIPTS, ALL) == SPLITS


def test_vendors_are_partitioned_with_the_expected_sizes() -> None:
    train, valid, test = (_vendor_ids(n) for n in ("train", "validation", "test"))
    assert not (train & valid or train & test or valid & test)
    assert train | valid | test == {vendor.id for vendor in VENDORS}
    assert (len(train), len(valid), len(test)) == (42, 9, 9)


def test_near_duplicates_appear_only_in_the_test_split() -> None:
    for name in ("train", "validation"):
        assert all(
            x.problem is not Problem.NEAR_DUPLICATE for x in SPLITS[name].invoices
        )
    assert any(x.problem is Problem.NEAR_DUPLICATE for x in SPLITS["test"].invoices)


def test_template_sets_are_disjoint_between_train_and_test() -> None:
    for name in ("train", "validation"):
        assert {v.template_id for v in SPLITS[name].vendors} <= {0, 1, 2, 3}
    assert {v.template_id for v in SPLITS["test"].vendors} <= {4, 5}


def test_every_record_follows_its_vendor() -> None:
    for split in SPLITS.values():
        ids = {vendor.id for vendor in split.vendors}
        po_ids = {order.id for order in split.orders}
        assert all(order.vendor_id in ids for order in split.orders)
        assert all(receipt.po_id in po_ids for receipt in split.receipts)
        assert all(x.invoice.vendor_id in ids for x in split.invoices)
        assert all(po in po_ids for x in split.invoices for po in x.po_ids)


def test_only_held_out_near_duplicates_are_dropped() -> None:
    test_ids = _vendor_ids("test")
    dropped = sum(
        x.problem is Problem.NEAR_DUPLICATE and x.invoice.vendor_id not in test_ids
        for x in ALL
    )
    kept = sum(len(split.invoices) for split in SPLITS.values())
    assert kept + dropped == len(ALL)
