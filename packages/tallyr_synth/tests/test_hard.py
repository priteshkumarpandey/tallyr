from random import Random

from tallyr_synth import SynthConfig, build_dataset, harden_split
from tallyr_synth.hard import _typo

CONFIG = SynthConfig(n_vendors=40, n_items=200, n_purchase_orders=3000)
_, SPLITS = build_dataset(CONFIG)
TEST = SPLITS["test"]
HARD = SPLITS["test_hard"]


def test_hard_splits_are_part_of_the_dataset() -> None:
    names = {"train", "validation", "test", "validation_hard", "test_hard"}
    assert set(SPLITS) == names


def test_hardening_is_reproducible() -> None:
    assert harden_split(CONFIG, "test", TEST) == HARD


def test_documents_and_ground_truth_are_unchanged() -> None:
    assert (HARD.vendors, HARD.orders, HARD.receipts) == (
        TEST.vendors,
        TEST.orders,
        TEST.receipts,
    )
    for hard, easy in zip(HARD.invoices, TEST.invoices, strict=True):
        assert (hard.po_ids, hard.grn_ids, hard.problem, hard.duplicate_of) == (
            easy.po_ids,
            easy.grn_ids,
            easy.problem,
            easy.duplicate_of,
        )
        assert hard.invoice.vendor_id == easy.invoice.vendor_id


def test_only_printed_fields_change() -> None:
    for hard, easy in zip(HARD.invoices, TEST.invoices, strict=True):
        restored = hard.invoice.model_copy(
            update={
                "po_number": easy.invoice.po_number,
                "vendor_name": easy.invoice.vendor_name,
                "lines": easy.invoice.lines,
            }
        )
        assert restored == easy.invoice


def test_a_typo_is_one_small_edit() -> None:
    rng = Random(1)
    for text in ("Hex bolt, 8 mm, heavy duty", "PO-001234", "ab"):
        for _ in range(50):
            new = _typo(text, rng)
            assert new != text
            assert abs(len(new) - len(text)) <= 1


def test_most_po_references_are_dropped() -> None:
    pairs = [
        easy.invoice.po_number is not None and hard.invoice.po_number is None
        for easy, hard in zip(TEST.invoices, HARD.invoices, strict=True)
        if easy.invoice.po_number is not None
    ]
    assert 0.5 < sum(pairs) / len(pairs) < 0.7
