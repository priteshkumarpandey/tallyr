from collections import Counter
from pathlib import Path

from tallyr_extract import PageWords, Word
from tallyr_extract.layout_data import (
    SCALE,
    level_for,
    make_example,
    read_examples,
    write_examples,
)
from tallyr_extract.ocr import OcrPage, OcrWord, noise_seed
from tallyr_extract.ocr_score import pair_words
from tallyr_extract.scan import rotation, transform_box

PAGE_SIZE = (595.28, 841.89)
SCALE_PX = 150 / 72


def _truth() -> PageWords:
    words = (
        Word(text="INV-1", box=(50.0, 50.0, 110.0, 62.0), label="NUMBER"),
        Word(text="Total", box=(300.0, 300.0, 340.0, 312.0), label="O"),
        Word(text="$12.50", box=(400.0, 300.0, 450.0, 312.0), label="TOTAL"),
    )
    return PageWords(key=7, template_id=2, page=PAGE_SIZE, words=words)


def _ocr_words(level: str, texts: list[str]) -> list[OcrWord]:
    page = _truth()
    size = (round(PAGE_SIZE[0] * SCALE_PX) + 1, round(PAGE_SIZE[1] * SCALE_PX) + 1)
    angle = rotation(level, noise_seed(level, page.key))
    found = []
    for word, text in zip(page.words, texts, strict=True):
        x0, y0, x1, y1 = (v * SCALE_PX for v in word.box)
        box = transform_box((x0, y0, x1, y1), angle, size)
        found.append(OcrWord(text=text, box=box, confidence=0.9))
    return found


def test_each_ocr_word_gets_the_label_of_the_printed_word_it_covers() -> None:
    ocr = OcrPage(key=7, words=tuple(_ocr_words("clean", ["INV-1", "Total", "$12.50"])))
    example = make_example(_truth(), ocr, "clean")
    assert example.words == ("INV-1", "Total", "$12.50")
    assert example.labels == ("NUMBER", "O", "TOTAL")
    assert example.template_id == 2
    assert example.level == "clean"


def test_a_misread_word_keeps_the_label_of_what_was_printed() -> None:
    ocr = OcrPage(key=7, words=tuple(_ocr_words("heavy", ["INV-l", "Total", "S12.5O"])))
    example = make_example(_truth(), ocr, "heavy")
    assert example.words[2] == "S12.5O"
    assert example.labels == ("NUMBER", "O", "TOTAL")


def test_a_word_that_covers_nothing_printed_is_outside_every_field() -> None:
    words = [*_ocr_words("clean", ["INV-1", "Total", "$12.50"])]
    words.append(OcrWord(text="smudge", box=(10.0, 900.0, 60.0, 930.0), confidence=0.2))
    example = make_example(_truth(), OcrPage(key=7, words=tuple(words)), "clean")
    assert example.labels[-1] == "O"
    assert len(example.words) == 4


def test_boxes_are_scaled_to_a_thousand_and_stay_inside_it() -> None:
    off_page = OcrWord(text="x", box=(-20.0, -5.0, 5000.0, 9000.0), confidence=0.5)
    words = (*_ocr_words("clean", ["INV-1", "Total", "$12.50"]), off_page)
    example = make_example(_truth(), OcrPage(key=7, words=words), "clean")
    for box in example.boxes:
        assert all(0 <= v <= SCALE for v in box)
    assert example.boxes[-1] == (0, 0, SCALE, SCALE)
    x0, y0, x1, y1 = example.boxes[0]
    assert x0 < x1 and y0 < y1
    assert abs(x0 - 50 / PAGE_SIZE[0] * SCALE) <= 2


def test_empty_ocr_words_are_dropped() -> None:
    words = (
        *_ocr_words("clean", ["INV-1", "Total", "$12.50"]),
        OcrWord(text=" ", box=(1.0, 1.0, 2.0, 2.0), confidence=0.1),
    )
    example = make_example(_truth(), OcrPage(key=7, words=words), "clean")
    assert len(example.words) == len(example.labels) == len(example.boxes) == 3


def test_the_pairing_is_the_one_the_ocr_scorer_uses() -> None:
    ocr = OcrPage(key=7, words=tuple(_ocr_words("light", ["INV-1", "Total", "$12.50"])))
    assert pair_words(_truth(), ocr, "light") == {0: 0, 1: 1, 2: 2}


def test_levels_are_stable_and_follow_the_planned_mix() -> None:
    assert level_for(123) == level_for(123)
    counts = Counter(level_for(key) for key in range(5000))
    assert 0.17 < counts["clean"] / 5000 < 0.23
    assert 0.27 < counts["light"] / 5000 < 0.33
    assert 0.46 < counts["heavy"] / 5000 < 0.54


def test_examples_survive_a_round_trip(tmp_path: Path) -> None:
    ocr = OcrPage(key=7, words=tuple(_ocr_words("clean", ["INV-1", "Total", "$12.50"])))
    examples = [make_example(_truth(), ocr, "clean")]
    write_examples(tmp_path / "layout" / "train.jsonl", examples)
    assert read_examples(tmp_path / "layout" / "train.jsonl") == examples
