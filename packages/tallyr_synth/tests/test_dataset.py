from pathlib import Path

from tallyr_synth import (
    SynthConfig,
    build_dataset,
    read_items,
    read_split,
    write_dataset,
)

CONFIG = SynthConfig(n_vendors=20, n_items=100, n_purchase_orders=500)


def test_dataset_survives_a_round_trip(tmp_path: Path) -> None:
    items, splits = build_dataset(CONFIG)
    write_dataset(tmp_path, items, splits)
    assert read_items(tmp_path) == items
    for name, split in splits.items():
        assert read_split(tmp_path, name) == split


def test_same_seed_writes_identical_files(tmp_path: Path) -> None:
    for run in ("a", "b"):
        items, splits = build_dataset(CONFIG)
        write_dataset(tmp_path / run, items, splits)
    files = sorted(
        path.relative_to(tmp_path / "a") for path in (tmp_path / "a").rglob("*.jsonl")
    )
    assert len(files) == 21
    for file in files:
        assert (tmp_path / "a" / file).read_bytes() == (
            tmp_path / "b" / file
        ).read_bytes()


def test_files_hold_one_record_per_line_with_lf_endings(tmp_path: Path) -> None:
    items, splits = build_dataset(CONFIG)
    write_dataset(tmp_path, items, splits)
    path = tmp_path / "test" / "invoices.jsonl"
    assert len(path.read_text(encoding="utf-8").splitlines()) == len(
        splits["test"].invoices
    )
    assert b"\r" not in path.read_bytes()
