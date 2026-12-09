"""Small, dependency-free statistics for paired system comparisons.

All comparisons are paired over the same items (sentences, requests), resampled with a seeded
bootstrap. p-values are two-sided bootstrap p-values; Holm's method corrects for several
comparisons against one baseline; McNemar's exact test compares two classifiers' hit/miss.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass

N_BOOT = 2000


@dataclass(frozen=True)
class Comparison:
    diff: float  # statistic(A) - statistic(B)
    ci95: tuple[float, float]
    p: float
    n: int

    def as_dict(self) -> dict[str, float | int | list[float]]:
        return {
            "diff": round(self.diff, 4),
            "ci95": [round(self.ci95[0], 4), round(self.ci95[1], 4)],
            "p": round(self.p, 4),
            "n": self.n,
        }


def _percentiles(values: list[float]) -> tuple[float, float]:
    values = sorted(values)
    lo = values[int(0.025 * len(values))]
    hi = values[min(len(values) - 1, int(0.975 * len(values)))]
    return lo, hi


def _p_value(boot: list[float]) -> float:
    below = sum(d <= 0 for d in boot) / len(boot)
    above = sum(d >= 0 for d in boot) / len(boot)
    return min(1.0, 2 * min(below, above))


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else float("nan")


def bootstrap_mean_ci(values: Sequence[float], seed: int = 0) -> tuple[float, float]:
    if len(values) < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    n = len(values)
    return _percentiles([mean([values[rng.randrange(n)] for _ in range(n)]) for _ in range(N_BOOT)])


def paired_mean(a: Sequence[float], b: Sequence[float], seed: int = 0) -> Comparison:
    """Difference of means of per-item scores, a[i] and b[i] measured on the same item i."""
    if len(a) != len(b):
        raise ValueError("paired samples must have the same length")
    diffs = [x - y for x, y in zip(a, b, strict=True)]
    n = len(diffs)
    if n < 2:
        return Comparison(mean(diffs), (float("nan"), float("nan")), float("nan"), n)
    rng = random.Random(seed)
    boot = [mean([diffs[rng.randrange(n)] for _ in range(n)]) for _ in range(N_BOOT)]
    return Comparison(mean(diffs), _percentiles(boot), _p_value(boot), n)


def paired_ratio(
    a: Sequence[tuple[float, float]], b: Sequence[tuple[float, float]], seed: int = 0
) -> Comparison:
    """Difference of corpus-level rates (sum of errors / sum of totals) such as WER, resampling
    items: a[i] = (errors, total) of system A on item i."""
    if len(a) != len(b):
        raise ValueError("paired samples must have the same length")
    n = len(a)

    def rate(rows: Sequence[tuple[float, float]], idx: Sequence[int]) -> float:
        total = sum(rows[i][1] for i in idx)
        return sum(rows[i][0] for i in idx) / total if total else 0.0

    every = range(n)
    diff = rate(a, every) - rate(b, every)
    if n < 2:
        return Comparison(diff, (float("nan"), float("nan")), float("nan"), n)
    rng = random.Random(seed)
    boot = []
    for _ in range(N_BOOT):
        idx = [rng.randrange(n) for _ in range(n)]
        boot.append(rate(a, idx) - rate(b, idx))
    return Comparison(diff, _percentiles(boot), _p_value(boot), n)


def mcnemar_exact(a_only: int, b_only: int) -> float:
    """Two-sided exact McNemar p-value from the discordant counts (A right & B wrong, and the
    reverse)."""
    n = a_only + b_only
    if n == 0:
        return 1.0
    k = min(a_only, b_only)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def holm(p_values: Sequence[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values, in the input order."""
    order = sorted(range(len(p_values)), key=lambda i: p_values[i])
    adjusted = [0.0] * len(p_values)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[i]))
        adjusted[i] = running
    return adjusted
