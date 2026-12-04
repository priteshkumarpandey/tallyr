import string
from random import Random

from tallyr_synth.config import SynthConfig
from tallyr_synth.models import LabeledInvoice, SplitData
from tallyr_synth.rng import stream_rng

DROP_REFERENCE = 0.6
TYPO_REFERENCE = 0.1
TYPO_NAME = 0.2
TYPO_LINE = 0.2


def _edit(text: str, rng: Random) -> str:
    i = rng.choice([k for k, char in enumerate(text) if char.isalnum()])
    match rng.choice(("delete", "swap", "replace")):
        case "delete":
            return text[:i] + text[i + 1 :]
        case "swap" if i + 1 < len(text):
            return text[:i] + text[i + 1] + text[i] + text[i + 2 :]
        case _:
            pool = "0123456789" if text[i].isdigit() else string.ascii_lowercase
            other = rng.choice(pool.replace(text[i].lower(), ""))
            return text[:i] + other + text[i + 1 :]


def _typo(text: str, rng: Random) -> str:
    edited = _edit(text, rng)
    while edited == text:
        edited = _edit(text, rng)
    return edited


def _harden(labeled: LabeledInvoice, rng: Random) -> LabeledInvoice:
    invoice = labeled.invoice
    changes: dict[str, object] = {}
    if invoice.po_number is not None:
        if rng.random() < DROP_REFERENCE:
            changes["po_number"] = None
        elif rng.random() < TYPO_REFERENCE:
            changes["po_number"] = _typo(invoice.po_number, rng)
    if invoice.vendor_name and rng.random() < TYPO_NAME:
        changes["vendor_name"] = _typo(invoice.vendor_name, rng)
    if rng.random() < TYPO_LINE:
        lines = list(invoice.lines)
        i = rng.randrange(len(lines))
        noisy = _typo(lines[i].description, rng)
        lines[i] = lines[i].model_copy(update={"description": noisy})
        changes["lines"] = lines
    return labeled.model_copy(update={"invoice": invoice.model_copy(update=changes)})


def harden_split(config: SynthConfig, name: str, split: SplitData) -> SplitData:
    rng = stream_rng(config.seed, f"hard:{name}")
    return split.model_copy(
        update={"invoices": tuple(_harden(x, rng) for x in split.invoices)}
    )
