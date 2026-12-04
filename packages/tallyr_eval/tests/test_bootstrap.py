import pandas as pd
import pytest

from tallyr_eval import vendor_bootstrap

TWO_VENDORS = pd.DataFrame(
    {"vendor_id": ["A"] * 5 + ["B"] * 5, "needs_review": [True] * 5 + [False] * 5}
)


def _share(df: pd.DataFrame) -> float:
    return float(df["needs_review"].mean())


def test_bootstrap_resamples_whole_vendors() -> None:
    result = vendor_bootstrap(TWO_VENDORS, _share, n_boot=200)
    assert result["low"] == 0.0
    assert result["high"] == 1.0


def test_bootstrap_is_reproducible_and_brackets_the_estimate() -> None:
    first = vendor_bootstrap(TWO_VENDORS, _share, n_boot=100, seed=3)
    assert first == vendor_bootstrap(TWO_VENDORS, _share, n_boot=100, seed=3)
    assert first["estimate"] == pytest.approx(0.5)
    assert first["low"] <= first["estimate"] <= first["high"]
