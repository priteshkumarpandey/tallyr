from pathlib import Path

from tallyr_extract import read_words, render_invoice, write_split
from tallyr_synth import SynthConfig, build_dataset

_, SPLITS = build_dataset(SynthConfig(n_vendors=20, n_items=100, n_purchase_orders=500))
TEST = SPLITS["test"]
KEYS = [0, 3, 7, 11]


def test_one_pdf_and_one_word_record_per_chosen_invoice(tmp_path: Path) -> None:
    write_split(tmp_path, TEST, KEYS)
    names = sorted(path.name for path in (tmp_path / "pdf").iterdir())
    assert names == [f"{key:05d}.pdf" for key in KEYS]
    assert [page.key for page in read_words(tmp_path)] == KEYS
    assert (tmp_path / "pdf" / "00000.pdf").read_bytes().startswith(b"%PDF")


def test_each_invoice_uses_the_template_of_its_vendor(tmp_path: Path) -> None:
    write_split(tmp_path, TEST, KEYS)
    template = {vendor.id: vendor.template_id for vendor in TEST.vendors}
    for page in read_words(tmp_path):
        vendor_id = TEST.invoices[page.key].invoice.vendor_id
        assert page.template_id == template[vendor_id]
        assert page.template_id in (4, 5)


def test_stored_words_match_a_fresh_render(tmp_path: Path) -> None:
    write_split(tmp_path, TEST, KEYS)
    page = read_words(tmp_path)[1]
    fresh = render_invoice(TEST.invoices[page.key].invoice, page.template_id)
    assert page.words == fresh.words
    assert (tmp_path / "pdf" / f"{page.key:05d}.pdf").read_bytes() == fresh.pdf


def test_writing_twice_gives_identical_files(tmp_path: Path) -> None:
    for run in ("a", "b"):
        write_split(tmp_path / run, TEST, KEYS)
    files = sorted(p.relative_to(tmp_path / "a") for p in (tmp_path / "a").rglob("*.*"))
    assert len(files) == len(KEYS) + 1
    for file in files:
        first = (tmp_path / "a" / file).read_bytes()
        assert first == (tmp_path / "b" / file).read_bytes()
