from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ProblemRates(Strict):
    price_mismatch: float = Field(0.03, ge=0, le=0.05)
    quantity_mismatch: float = Field(0.025, ge=0, le=0.05)
    missing_grn: float = Field(0.02, ge=0, le=0.05)
    exact_duplicate: float = Field(0.02, ge=0, le=0.05)
    near_duplicate: float = Field(0.015, ge=0, le=0.05)
    bank_change: float = Field(0.02, ge=0, le=0.05)
    vendor_name_variant: float = Field(0.02, ge=0, le=0.05)

    @property
    def total(self) -> float:
        return float(sum(self.model_dump().values()))


class SynthConfig(Strict):
    seed: int = 42
    n_vendors: int = Field(400, gt=0)
    n_items: int = Field(1500, gt=0)
    n_purchase_orders: int = Field(19000, gt=0)
    price_tolerance: float = Field(0.02, ge=0, lt=1)
    quantity_tolerance: float = Field(0.02, ge=0, lt=1)
    full_receipt_share: float = Field(0.70, ge=0, le=1)
    partial_receipt_share: float = Field(0.25, ge=0, le=1)
    problem_rates: ProblemRates = ProblemRates()

    @model_validator(mode="after")
    def _shares_fit(self) -> Self:
        if self.full_receipt_share + self.partial_receipt_share > 1:
            raise ValueError("receipt shares must sum to at most 1")
        return self


def load_config(path: Path | None = None) -> SynthConfig:
    if path is None:
        return SynthConfig()
    return SynthConfig.model_validate(yaml.safe_load(path.read_text()) or {})
