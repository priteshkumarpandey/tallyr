import re

from rapidfuzz import fuzz, process

from tallyr_synth import Vendor

FUZZY_CUTOFF = 92
_LONG_FORMS = {"INCORPORATED": "INC", "CORPORATION": "CORP", "LIMITED": "LTD"}


def normalize_name(name: str) -> str:
    words = re.sub(r"[^A-Z0-9]+", " ", name.upper().replace(".", "")).split()
    return " ".join(_LONG_FORMS.get(word, word) for word in words)


class VendorResolver:
    def __init__(self, vendors: list[Vendor]) -> None:
        self._by_name = {normalize_name(v.legal_name): v.id for v in vendors}
        self._by_account = {(v.bank_routing, v.bank_account): v.id for v in vendors}
        self._names = list(self._by_name)

    def resolve(
        self, name: str | None, routing: str | None, account: str | None
    ) -> str | None:
        key = normalize_name(name or "")
        if key in self._by_name:
            return self._by_name[key]
        if key:
            hit = process.extractOne(
                key, self._names, scorer=fuzz.ratio, score_cutoff=FUZZY_CUTOFF
            )
            if hit:
                return self._by_name[hit[0]]
        if routing is None or account is None:
            return None
        return self._by_account.get((routing, account))
