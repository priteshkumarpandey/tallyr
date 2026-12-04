from pathlib import Path

import pytest
from pydantic import ValidationError

from tallyr_synth import SynthConfig, load_config

DEFAULT_YAML = Path(__file__).parents[3] / "configs" / "synth_default.yaml"


def test_default_yaml_matches_defaults() -> None:
    assert load_config(DEFAULT_YAML) == SynthConfig()


def test_default_problem_rate_is_fifteen_percent() -> None:
    assert SynthConfig().problem_rates.total == pytest.approx(0.15)


def test_yaml_overrides_only_given_keys(tmp_path: Path) -> None:
    path = tmp_path / "tiny.yaml"
    path.write_text("n_vendors: 5\nproblem_rates:\n  bank_change: 0.01\n")
    config = load_config(path)
    assert config.n_vendors == 5
    assert config.problem_rates.bank_change == 0.01
    assert config.n_items == 1500


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "typo.yaml"
    path.write_text("n_vendor: 5\n")
    with pytest.raises(ValidationError):
        load_config(path)


def test_receipt_shares_cannot_exceed_one() -> None:
    with pytest.raises(ValidationError):
        SynthConfig(full_receipt_share=0.8, partial_receipt_share=0.4)
