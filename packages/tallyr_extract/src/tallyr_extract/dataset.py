from collections.abc import Iterator
from pathlib import Path

from tallyr_core.schemas import Frozen
from tallyr_extract.render import RenderedInvoice, Word, render_invoice
from tallyr_synth import SplitData


class PageWords(Frozen):
    key: int
    template_id: int
    page: tuple[float, float]
    words: tuple[Word, ...]


def render_split(
    split: SplitData, keys: list[int]
) -> Iterator[tuple[int, RenderedInvoice]]:
    # vendor_id only picks the layout here. Rendering is the generator side.
    template = {vendor.id: vendor.template_id for vendor in split.vendors}
    for key in keys:
        invoice = split.invoices[key].invoice
        yield key, render_invoice(invoice, template[invoice.vendor_id])


def write_split(folder: Path, split: SplitData, keys: list[int]) -> None:
    (folder / "pdf").mkdir(parents=True, exist_ok=True)
    with (folder / "words.jsonl").open("w", encoding="utf-8", newline="\n") as file:
        for key, rendered in render_split(split, keys):
            (folder / "pdf" / f"{key:05d}.pdf").write_bytes(rendered.pdf)
            page = PageWords(
                key=key,
                template_id=rendered.template_id,
                page=rendered.page,
                words=rendered.words,
            )
            file.write(page.model_dump_json() + "\n")


def read_words(folder: Path) -> list[PageWords]:
    with (folder / "words.jsonl").open(encoding="utf-8") as file:
        return [PageWords.model_validate_json(line) for line in file]
