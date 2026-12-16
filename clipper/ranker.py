"""Gabungan skor rumus dan model: alpha mulai 1 dan turun bertahap seiring data berlabel, minimum 0.3."""
from __future__ import annotations

from clipper.signals import rank_normalize


def alpha(n_labeled: int) -> float:
    return max(0.3, 1.0 - 0.007 * n_labeled)


def blend(formula: list[float], model: list[float] | None, n_labeled: int) -> list[float]:
    f = rank_normalize(formula)
    if model is None:
        return f
    m = rank_normalize(model)
    a = alpha(n_labeled)
    return [a * x + (1.0 - a) * y for x, y in zip(f, m)]
