import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import numpy as np
from numpy.typing import NDArray
from pydantic import ValidationError

from tallyr_core.schemas import Frozen
from tallyr_extract.dataset import read_words
from tallyr_extract.scan import degrade, rasterize


class OcrWord(Frozen):
    text: str
    box: tuple[float, float, float, float]
    confidence: float


class OcrPage(Frozen):
    key: int
    words: tuple[OcrWord, ...]


class Engine(Protocol):
    name: str

    def read(self, image: NDArray[np.uint8]) -> list[OcrWord]: ...


def noise_seed(level: str, key: int) -> int:
    return zlib.crc32(f"{level}:{key}".encode())


def cache_path(out_dir: Path, engine: str, split: str, level: str) -> Path:
    return out_dir / engine / f"{split}_{level}.jsonl"


def read_cache(path: Path) -> dict[int, OcrPage]:
    if not path.exists():
        return {}
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line]
    pages = []
    for i, line in enumerate(lines):
        try:
            pages.append(OcrPage.model_validate_json(line))
        except ValidationError:
            if i < len(lines) - 1:
                raise
            # a run stopped in the middle of its last line, so drop it
            text = "".join(page.model_dump_json() + "\n" for page in pages)
            path.write_text(text, encoding="utf-8", newline="\n")
    return {page.key: page for page in pages}


def pick_keys(keys: list[int], limit: int | None) -> list[int]:
    if limit is None or limit >= len(keys):
        return keys
    return keys[:: len(keys) // limit][:limit]


def run_ocr(
    engine: Engine,
    rendered: Path,
    out_dir: Path,
    split: str,
    level: str,
    limit: int | None = None,
    keys: Sequence[int] | None = None,
) -> dict[int, OcrPage]:
    path = cache_path(out_dir, engine.name, split, level)
    done = read_cache(path)
    chosen = (
        list(keys)
        if keys is not None
        else pick_keys([page.key for page in read_words(rendered / split)], limit)
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        for key in (k for k in chosen if k not in done):
            pdf = (rendered / split / "pdf" / f"{key:05d}.pdf").read_bytes()
            image = degrade(rasterize(pdf), level, noise_seed(level, key))
            page = OcrPage(key=key, words=tuple(engine.read(np.asarray(image))))
            file.write(page.model_dump_json() + "\n")
            file.flush()
            done[key] = page
    return {key: done[key] for key in chosen}
