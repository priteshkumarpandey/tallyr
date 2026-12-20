import math
from collections import defaultdict
from collections.abc import Iterable

import numpy as np
from numpy.typing import NDArray
from rapidfuzz import fuzz

from tallyr_extract.dataset import PageWords
from tallyr_extract.ocr import OcrPage, noise_seed
from tallyr_extract.scan import DPI, rotation, transform_box

MIN_IOU = 0.3
Boxes = NDArray[np.float64]


def _boxes(items: Iterable[tuple[float, float, float, float]]) -> Boxes:
    return np.array(list(items), dtype=np.float64).reshape(-1, 4)


def _iou(a: Boxes, b: Boxes) -> Boxes:
    x0 = np.maximum(a[:, None, 0], b[None, :, 0])
    y0 = np.maximum(a[:, None, 1], b[None, :, 1])
    x1 = np.minimum(a[:, None, 2], b[None, :, 2])
    y1 = np.minimum(a[:, None, 3], b[None, :, 3])
    inside = np.clip(x1 - x0, 0, None) * np.clip(y1 - y0, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return np.asarray(inside / (area_a[:, None] + area_b[None, :] - inside))


def match(truth: Boxes, found: Boxes) -> dict[int, int]:
    if not len(truth) or not len(found):
        return {}
    grid = _iou(truth, found)
    pairs: dict[int, int] = {}
    used: set[int] = set()
    for flat in np.argsort(-grid, axis=None):
        i, j = divmod(int(flat), grid.shape[1])
        if grid[i, j] < MIN_IOU:
            break
        if i not in pairs and j not in used:
            pairs[i] = j
            used.add(j)
    return pairs


def pair_words(
    page: PageWords, found: OcrPage, level: str, dpi: int = DPI
) -> dict[int, int]:
    scale = dpi / 72
    size = (math.ceil(page.page[0] * scale), math.ceil(page.page[1] * scale))
    angle = rotation(level, noise_seed(level, page.key))
    boxes = _boxes(
        transform_box(
            (w.box[0] * scale, w.box[1] * scale, w.box[2] * scale, w.box[3] * scale),
            angle,
            size,
        )
        for w in page.words
    )
    return match(boxes, _boxes(w.box for w in found.words))


def score(
    truth: list[PageWords], ocr: dict[int, OcrPage], level: str, dpi: int = DPI
) -> dict[str, dict[str, float]]:
    rows: defaultdict[str, list[float]] = defaultdict(lambda: [0.0] * 4)
    read = matched = 0
    for page in truth:
        found = ocr[page.key].words
        pairs = pair_words(page, ocr[page.key], level, dpi)
        read += len(found)
        matched += len(pairs)
        for i, word in enumerate(page.words):
            for row in (rows[word.label], rows["ALL"]):
                row[0] += 1
                if i in pairs:
                    text = found[pairs[i]].text
                    row[1] += 1
                    row[2] += text == word.text
                    row[3] += fuzz.ratio(text, word.text) / 100
    report = {
        label: {
            "words": row[0],
            "found": row[1] / row[0],
            "exact": row[2] / row[0],
            "similarity": row[3] / row[1] if row[1] else math.nan,
        }
        for label, row in rows.items()
    }
    if "ALL" in report:
        report["ALL"]["precision"] = matched / read if read else math.nan
    return report


def misses(
    truth: list[PageWords],
    ocr: dict[int, OcrPage],
    level: str,
    label: str,
    dpi: int = DPI,
) -> list[tuple[int, str, str | None]]:
    """Printed words of one label that OCR lost (None) or misread."""
    result = []
    for page in truth:
        found = ocr[page.key].words
        pairs = pair_words(page, ocr[page.key], level, dpi)
        for i, word in enumerate(page.words):
            if word.label != label:
                continue
            read = found[pairs[i]].text if i in pairs else None
            if read != word.text:
                result.append((page.key, word.text, read))
    return result
