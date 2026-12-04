import math

import numpy as np
import pandas as pd

from tallyr_eval.tables import with_outcomes

AUTO = "auto"


def budget_metrics(df: pd.DataFrame, budget: float) -> dict[str, float]:
    n = len(df)
    k = math.ceil(budget * n - 1e-9)
    positives = df["needs_review"].to_numpy(dtype=bool)
    order = np.argsort(-df["score"].to_numpy(dtype=float), kind="stable")
    caught = int(positives[order[:k]].sum())
    total = int(positives.sum())
    return {
        "recall": caught / total if total else math.nan,
        "precision": caught / k if k else math.nan,
        "ceiling": min(1.0, k / total) if total else math.nan,
        "random_recall": k / n if n else math.nan,
    }


def automation_curve(df: pd.DataFrame) -> pd.DataFrame:
    ranked = with_outcomes(df).sort_values("score", kind="stable")
    scores = ranked["score"].to_numpy(dtype=float)
    errors = ranked["is_error"].to_numpy(dtype=int).cumsum()
    posted = np.arange(1, len(ranked) + 1)
    last_of_tie = np.append(scores[1:] != scores[:-1], True)
    return pd.DataFrame(
        {
            "threshold": scores[last_of_tie],
            "automation_rate": posted[last_of_tie] / len(ranked),
            "error_rate": errors[last_of_tie] / posted[last_of_tie],
        }
    )


def threshold_for_error(curve: pd.DataFrame, max_error: float) -> float:
    reachable = curve[curve["error_rate"] <= max_error]
    if reachable.empty:
        return math.nan
    best = int(np.argmax(reachable["automation_rate"].to_numpy()))
    return float(reachable["threshold"].to_numpy()[best])


def routing_metrics(df: pd.DataFrame) -> dict[str, float]:
    outcomes = with_outcomes(df)
    posted = outcomes[outcomes["route"] == AUTO]
    return {
        "automation_rate": len(posted) / len(outcomes) if len(outcomes) else math.nan,
        "error_rate": float(posted["is_error"].mean()) if len(posted) else math.nan,
    }


def operating_point(df: pd.DataFrame, threshold: float) -> dict[str, float]:
    route = np.where(df["score"] <= threshold, AUTO, "review")
    return routing_metrics(df.assign(route=route))
