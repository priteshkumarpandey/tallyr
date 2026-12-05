from datetime import date
from decimal import Decimal

import pytest
from PIL import Image, ImageChops

from tallyr_core import Invoice, InvoiceLine
from tallyr_extract import LEVELS, degrade, rasterize, render_invoice

INVOICE = Invoice(
    invoice_number="INV-1",
    vendor_id="V-1",
    vendor_name="Harbor Tools Inc",
    invoice_date=date(2025, 3, 1),
    currency="USD",
    lines=[InvoiceLine(description="Bolt", quantity=Decimal(2), unit_price=Decimal(3))],
)
CLEAN = rasterize(render_invoice(INVOICE, 0).pdf)


def _same(a: Image.Image, b: Image.Image) -> bool:
    return ImageChops.difference(a, b).getbbox() is None


def test_rasterized_page_size_follows_the_dpi() -> None:
    assert rasterize(render_invoice(INVOICE, 0).pdf, 72).size == (596, 842)
    assert CLEAN.size == (1241, 1754)


def test_clean_level_changes_nothing() -> None:
    assert degrade(CLEAN, "clean", seed=1) is CLEAN


@pytest.mark.parametrize("level", ["light", "heavy"])
def test_noise_levels_change_the_image_but_not_its_size(level: str) -> None:
    noisy = degrade(CLEAN, level, seed=1)
    assert noisy.size == CLEAN.size
    assert not _same(noisy, CLEAN)


def test_noise_is_reproducible_and_depends_on_the_seed() -> None:
    assert _same(degrade(CLEAN, "heavy", 5), degrade(CLEAN, "heavy", 5))
    assert not _same(degrade(CLEAN, "heavy", 5), degrade(CLEAN, "heavy", 6))


def test_heavy_noise_is_stronger_than_light() -> None:
    def gap(level: str) -> int:
        diff = ImageChops.difference(degrade(CLEAN, level, 1), CLEAN)
        return sum(diff.convert("L").histogram()[40:])

    assert gap("heavy") > gap("light")
    assert LEVELS == ("clean", "light", "heavy")
