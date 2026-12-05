import math
import random

import pytest

from bondengine.elasticity import (estimate_elasticity, optimal_quote,
                                   yield_elasticity_of_price)


def test_recovers_true_elasticity_from_noisy_data():
    rng = random.Random(1)
    P = [95 + i * 0.25 for i in range(40)]
    Q = [1e6 * (p / 100) ** -12 * math.exp(rng.gauss(0, 0.03)) for p in P]
    e = estimate_elasticity(P, Q)
    assert e.ci95[0] < -12 < e.ci95[1]
    assert e.elastic and e.r2 > 0.95


def test_exact_power_law_is_recovered_exactly():
    P = [90, 95, 100, 105]
    Q = [1000 * (p / 100) ** -3 for p in P]
    assert estimate_elasticity(P, Q).e == pytest.approx(-3, abs=1e-12)


def test_degenerate_inputs_rejected():
    with pytest.raises(ValueError): estimate_elasticity([100, 100, 100], [1, 2, 3])
    with pytest.raises(ValueError): estimate_elasticity([1, 2], [1, 2])
    with pytest.raises(ValueError): estimate_elasticity([1, 2, 3], [1, -2, 3])


def test_optimal_quote_markup_rule():
    assert optimal_quote(97.5, -40) == pytest.approx(97.5 * 40 / 39)
    with pytest.raises(ValueError): optimal_quote(97.5, -0.8)


def test_yield_elasticity_sign():
    assert yield_elasticity_of_price(5.0, 0.06) == pytest.approx(-0.3)
