from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from tallyr_extract import PageWords, Word, degrade, read_words, write_split
from tallyr_extract.ocr import (
    OcrPage,
    OcrWord,
    cache_path,
    noise_seed,
    pick_keys,
    read_cache,
    run_ocr,
)
from tallyr_extract.ocr_score import misses, score
from tallyr_extract.scan import rotation, transform_box
from tallyr_synth import SynthConfig, build_dataset

_, SPLITS = build_dataset(SynthConfig(n_vendors=20, n_items=100, n_purchase_orders=500))
KEYS = [0, 2, 4, 6, 8]


class CountingEngine:
    name = "fake"

    def __init__(self) -> None:
        self.calls = 0

    def read(self, image: NDArray[np.uint8]) -> list[OcrWord]:
        self.calls += 1
        return [OcrWord(text="x", box=(1.0, 2.0, 3.0, 4.0), confidence=0.5)]


@pytest.fixture
def rendered(tmp_path: Path) -> Path:
    write_split(tmp_path / "rendered" / "test", SPLITS["test"], KEYS)
    return tmp_path / "rendered"


def test_ocr_runs_once_per_page_and_resumes_from_the_cache(
    rendered: Path, tmp_path: Path
) -> None:
    out = tmp_path / "ocr"
    engine = CountingEngine()
    first = run_ocr(engine, rendered, out, "test", "clean", limit=3)
    assert engine.calls == len(first) == 3
    second = run_ocr(engine, rendered, out, "test", "clean")
    assert engine.calls == len(KEYS)
    assert {key: second[key] for key in first} == first
    run_ocr(engine, rendered, out, "test", "clean")
    assert engine.calls == len(KEYS)


def test_a_truncated_last_line_is_dropped_and_redone(
    rendered: Path, tmp_path: Path
) -> None:
    out = tmp_path / "ocr"
    engine = CountingEngine()
    run_ocr(engine, rendered, out, "test", "clean")
    path = cache_path(out, "fake", "test", "clean")
    path.write_text(path.read_text().rstrip("\n")[:-15], encoding="utf-8")
    assert len(read_cache(path)) == len(KEYS) - 1
    run_ocr(engine, rendered, out, "test", "clean")
    assert len(read_cache(path)) == len(KEYS)


def test_pick_keys_spreads_the_choice_across_the_split() -> None:
    keys = list(range(100))
    assert pick_keys(keys, None) == keys
    assert pick_keys(keys, 10) == [0, 10, 20, 30, 40, 50, 60, 70, 80, 90]
    assert len(pick_keys(keys, 30)) == 30


def _truth() -> list[PageWords]:
    words = (
        Word(text="INV-1", box=(50.0, 50.0, 110.0, 62.0), label="NUMBER"),
        Word(text="$12.50", box=(400.0, 300.0, 450.0, 312.0), label="TOTAL"),
    )
    return [PageWords(key=7, template_id=0, page=(595.28, 841.89), words=words)]


def _ocr_of(truth: list[PageWords], level: str, texts: list[str]) -> dict[int, OcrPage]:
    page = truth[0]
    scale = 150 / 72
    size = (round(page.page[0] * scale) + 1, round(page.page[1] * scale) + 1)
    angle = rotation(level, noise_seed(level, page.key))
    found = []
    for word, text in zip(page.words, texts, strict=True):
        x0, y0, x1, y1 = (v * scale for v in word.box)
        box = transform_box((x0, y0, x1, y1), angle, size)
        found.append(OcrWord(text=text, box=box, confidence=0.9))
    return {page.key: OcrPage(key=page.key, words=tuple(found))}


@pytest.mark.parametrize("level", ["clean", "light", "heavy"])
def test_perfect_ocr_scores_one_at_every_noise_level(level: str) -> None:
    truth = _truth()
    report = score(truth, _ocr_of(truth, level, ["INV-1", "$12.50"]), level)
    assert report["ALL"]["found"] == 1.0
    assert report["ALL"]["exact"] == 1.0
    assert report["ALL"]["precision"] == 1.0


def test_a_misread_word_counts_as_found_but_not_exact() -> None:
    truth = _truth()
    report = score(truth, _ocr_of(truth, "clean", ["INV-1", "$12.5O"]), "clean")
    assert report["TOTAL"]["found"] == 1.0
    assert report["TOTAL"]["exact"] == 0.0
    assert 0.8 < report["TOTAL"]["similarity"] < 1.0
    assert report["NUMBER"]["exact"] == 1.0
    assert report["ALL"]["exact"] == 0.5


def test_missing_and_extra_words_lower_recall_and_precision() -> None:
    truth = _truth()
    ocr = _ocr_of(truth, "clean", ["INV-1", "$12.50"])
    extra = OcrWord(text="noise", box=(10.0, 10.0, 20.0, 20.0), confidence=0.1)
    page = ocr[7]
    ocr[7] = OcrPage(key=7, words=(page.words[0], extra))
    report = score(truth, ocr, "clean")
    assert report["ALL"]["found"] == 0.5
    assert report["ALL"]["precision"] == 0.5


def _dark_box(image: Image.Image) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(np.asarray(image.convert("L")) < 128)
    return (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


def _page_with_square() -> Image.Image:
    image = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(image).rectangle((250, 60, 330, 100), fill="black")
    return image


@pytest.mark.parametrize("angle", [-10.0, 7.0, 15.0])
def test_transform_box_follows_a_counterclockwise_page_rotation(angle: float) -> None:
    rotated = _page_with_square().rotate(angle, fillcolor=(255, 255, 255))
    expected = transform_box((250, 60, 331, 101), angle, (400, 300))
    seen = _dark_box(rotated)
    assert all(abs(a - b) < 3 for a, b in zip(seen, expected, strict=True))


def test_degrade_rotates_by_the_angle_that_rotation_reports() -> None:
    seed = 3
    degraded = degrade(_page_with_square(), "light", seed)
    expected = transform_box((250, 60, 331, 101), rotation("light", seed), (400, 300))
    assert all(
        abs(a - b) < 3 for a, b in zip(_dark_box(degraded), expected, strict=True)
    )


def test_rotation_is_zero_when_clean_and_bounded_otherwise() -> None:
    assert rotation("clean", 5) == 0.0
    assert all(abs(rotation("heavy", s)) <= 1.5 for s in range(50))
    assert rotation("heavy", 1) == rotation("heavy", 1)


def test_stored_words_can_be_read_back_for_scoring(rendered: Path) -> None:
    assert [p.key for p in read_words(rendered / "test")] == KEYS


def test_misses_lists_misread_and_lost_words_of_one_label() -> None:
    truth = _truth()
    ocr = _ocr_of(truth, "light", ["INV-1", "$12.5O"])
    assert misses(truth, ocr, "light", "TOTAL") == [(7, "$12.50", "$12.5O")]
    assert misses(truth, ocr, "light", "NUMBER") == []
    page = ocr[7]
    ocr[7] = OcrPage(key=7, words=page.words[:1])
    assert misses(truth, ocr, "light", "TOTAL") == [(7, "$12.50", None)]


def test_explicit_keys_override_the_limit_and_run_only_those_pages(
    rendered: Path, tmp_path: Path
) -> None:
    engine = CountingEngine()
    pages = run_ocr(engine, rendered, tmp_path / "ocr", "test", "clean", keys=[2, 6])
    assert sorted(pages) == [2, 6]
    assert engine.calls == 2
