from rapidfuzz import fuzz, process

from tallyr_synth import Item

ITEM_CUTOFF = 90


class ItemResolver:
    def __init__(self, items: list[Item], fuzzy: bool = False) -> None:
        self._by_description = {item.description: item.id for item in items}
        self._descriptions = list(self._by_description)
        self._fuzzy = fuzzy

    def resolve(self, description: str) -> str | None:
        if description in self._by_description:
            return self._by_description[description]
        if not self._fuzzy:
            return None
        hit = process.extractOne(
            description, self._descriptions, scorer=fuzz.ratio, score_cutoff=ITEM_CUTOFF
        )
        return self._by_description[hit[0]] if hit else None
