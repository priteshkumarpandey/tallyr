from collections.abc import Callable

import numpy as np
import pandas as pd


def vendor_bootstrap(
    df: pd.DataFrame,
    metric: Callable[[pd.DataFrame], float],
    n_boot: int = 1000,
    seed: int = 0,
) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    by_vendor = list(df.groupby("vendor_id").indices.values())
    draws = []
    for _ in range(n_boot):
        picked = rng.integers(len(by_vendor), size=len(by_vendor))
        rows = np.concatenate([by_vendor[i] for i in picked])
        draws.append(metric(df.iloc[rows].reset_index(drop=True)))
    low, high = np.nanpercentile(draws, [2.5, 97.5])
    return {"estimate": metric(df), "low": float(low), "high": float(high)}
