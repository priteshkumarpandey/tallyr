from typing import Any

import numpy as np
from numpy.typing import NDArray

from tallyr_extract.ocr import OcrWord


def words_from_page(page: Any, width: int, height: int) -> list[OcrWord]:
    words = []
    for block in page.blocks:
        for line in block.lines:
            for word in line.words:
                (x0, y0), (x1, y1) = word.geometry
                box = (x0 * width, y0 * height, x1 * width, y1 * height)
                words.append(
                    OcrWord(text=word.value, box=box, confidence=float(word.confidence))
                )
    return words


class DoctrEngine:
    def __init__(
        self, det_arch: str = "fast_base", reco_arch: str = "crnn_vgg16_bn"
    ) -> None:
        import torch
        from doctr.models import ocr_predictor

        self.name = f"doctr-{det_arch}-{reco_arch}"
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self._model = ocr_predictor(det_arch, reco_arch, pretrained=True)
        self._model = self._model.to(self.device)

    def read(self, image: NDArray[np.uint8]) -> list[OcrWord]:
        height, width = image.shape[:2]
        result = self._model([image])
        return words_from_page(result.pages[0], width, height)
