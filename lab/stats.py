"""Statistical gating for experiment promotion."""

from __future__ import annotations

import math
import random
from typing import Any


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def stdev(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def bootstrap_ci(xs: list[float], n: int = 2000, alpha: float = 0.05,
                 seed: int = 0) -> tuple[float, float]:
    if not xs:
        return (0.0, 0.0)
    rng = random.Random(seed)
    means = sorted(mean([rng.choice(xs) for _ in xs]) for _ in range(n))
    lo = means[int((alpha / 2) * n)]
    hi = means[int((1 - alpha / 2) * n) - 1]
    return (round(lo, 6), round(hi, 6))


def compare(baseline: list[float], candidate: list[float],
            seed: int = 0) -> dict[str, Any]:
    """Compare candidate vs baseline with a bootstrap CI on the difference.

    Positive effect = candidate better. Significant if the CI of the
    difference excludes zero and the effect clears `min_effect`.
    """
    eff = mean(candidate) - mean(baseline)
    rng = random.Random(seed)
    if baseline and candidate:
        diffs = sorted(mean([rng.choice(candidate) for _ in candidate])
                       - mean([rng.choice(baseline) for _ in baseline])
                       for _ in range(2000))
        lo, hi = diffs[int(0.025 * 2000)], diffs[int(0.975 * 2000) - 1]
    else:
        lo = hi = eff
    return {
        "baseline_mean": round(mean(baseline), 6),
        "candidate_mean": round(mean(candidate), 6),
        "effect": round(eff, 6),
        "ci_low": round(lo, 6),
        "ci_high": round(hi, 6),
        "ci_excludes_zero": (lo > 0) or (hi < 0),
        "significant": (lo > 0),
    }


def gate(comparison: dict[str, Any], min_effect: float = 0.0) -> dict[str, Any]:
    promote = bool(comparison["significant"]
                   and comparison["effect"] > min_effect)
    return {**comparison, "min_effect": min_effect, "promote": promote}
