from __future__ import annotations

from clipper.ranker import alpha, blend
from clipper.signals import rank_normalize


def test_alpha_starts_at_one_and_floors_at_point_three() -> None:
    assert alpha(0) == 1.0
    assert abs(alpha(100) - 0.3) < 1e-9
    assert alpha(1000) == 0.3


def test_blend_without_model_equals_formula_ranking() -> None:
    formula = [0.1, 0.9, 0.5]
    assert blend(formula, None, 50) == rank_normalize(formula)


def test_blend_keeps_length() -> None:
    out = blend([0.1, 0.9, 0.5, 0.2], [3.0, 1.0, 2.0, 0.0], n_labeled=100)
    assert len(out) == 4


def test_blend_weights_follow_alpha() -> None:
    formula, model = [0.0, 1.0], [1.0, 0.0]  # berlawanan
    assert blend(formula, model, n_labeled=0)[1] > blend(formula, model, n_labeled=0)[0]  # alpha 1: rumus
    assert blend(formula, model, n_labeled=1000)[0] > blend(formula, model, n_labeled=1000)[1]  # alpha 0.3: model
