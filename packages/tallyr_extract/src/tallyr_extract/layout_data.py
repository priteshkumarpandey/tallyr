import math
import zlib
from pathlib import Path

from tallyr_core.schemas import Frozen
from tallyr_extract.dataset import PageWords
from tallyr_extract.ocr import OcrPage
from tallyr_extract.ocr_score import pair_words
from tallyr_extract.scan import DPI

SCALE = 1000


class LayoutExample(Frozen):
    key: int
    level: str
    template_id: int
    words: tuple[str, ...]
    boxes: tuple[tuple[int, int, int, int], ...]
    labels: tuple[str, ...]


def level_for(key: int) -> str:
    """Training pages mix 20% clean, 30% light and 50% heavy noise."""
    slot = zlib.crc32(f"level:{key}".encode()) % 10
    return "clean" if slot < 2 else "light" if slot < 5 else "heavy"


def _scaled(value: float, size: int) -> int:
    return max(0, min(SCALE, round(value / size * SCALE)))


def make_example(
    page: PageWords, ocr: OcrPage, level: str, dpi: int = DPI
) -> LayoutExample:
    """Label each OCR word with the field of the printed word it overlaps."""
    scale = dpi / 72
    width, height = math.ceil(page.page[0] * scale), math.ceil(page.page[1] * scale)
    label_of = {
        j: page.words[i].label for i, j in pair_words(page, ocr, level, dpi).items()
    }
    words, boxes, labels = [], [], []
    for j, word in enumerate(ocr.words):
        if not word.text.strip():
            continue
        x0, y0, x1, y1 = word.box
        words.append(word.text)
        boxes.append(
            (
                _scaled(x0, width),
                _scaled(y0, height),
                _scaled(x1, width),
                _scaled(y1, height),
            )
        )
        labels.append(label_of.get(j, "O"))
    return LayoutExample(
        key=page.key,
        level=level,
        template_id=page.template_id,
        words=tuple(words),
        boxes=tuple(boxes),
        labels=tuple(labels),
    )


def write_examples(path: Path, examples: list[LayoutExample]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for example in examples:
            file.write(example.model_dump_json() + "\n")


def read_examples(path: Path) -> list[LayoutExample]:
    with path.open(encoding="utf-8") as file:
        return [LayoutExample.model_validate_json(line) for line in file if line]
