import numpy as np
import pytest

pytest.importorskip("doctr")

from doctr.io import elements

from tallyr_extract.doctr_engine import words_from_page

Geometry = tuple[tuple[float, float], tuple[float, float]]


def _word(text: str, geometry: Geometry) -> elements.Word:
    return elements.Word(text, 0.97, geometry, 1.0, {"value": 0, "confidence": 1.0})


def _page() -> elements.Page:
    first = elements.Line(
        [
            _word("Hex", ((0.1, 0.2), (0.2, 0.25))),
            _word("bolt,", ((0.22, 0.2), (0.3, 0.25))),
        ]
    )
    second = elements.Line([_word("$12.50", ((0.5, 0.6), (0.7, 0.65)))])
    blocks = [elements.Block([first]), elements.Block([second])]
    return elements.Page(np.zeros((100, 200, 3), np.uint8), blocks, 0, (100, 200))


def test_doctr_words_become_pixel_boxes() -> None:
    words = words_from_page(_page(), width=200, height=100)
    assert [w.text for w in words] == ["Hex", "bolt,", "$12.50"]
    assert words[0].box == pytest.approx((20.0, 20.0, 40.0, 25.0))
    assert words[2].box == pytest.approx((100.0, 60.0, 140.0, 65.0))
    assert words[0].confidence == pytest.approx(0.97)
