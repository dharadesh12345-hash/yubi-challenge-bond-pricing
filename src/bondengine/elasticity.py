"""Price elasticity of demand and price sensitivity.

* ``estimate_elasticity``  : constant-elasticity demand  ln Q = a + e ln P  by OLS,
  with standard error, R^2 and a t-based 95% interval.
* ``optimal_quote``        : profit-maximising price for cost c under that model,
  P* = c * e / (1 + e)  (valid only when e < -1; otherwise no interior optimum).
* ``yield_elasticity_of_price`` : d ln P / d ln y = -ModDur * y  (rate sensitivity).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

# two-sided 97.5% Student-t quantiles for df=1..30 (then normal 1.96)
_T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
         2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
         2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


@dataclass(frozen=True)
class Elasticity:
    e: float
    intercept: float
    se: float
    r2: float
    ci95: tuple
    n: int

    @property
    def elastic(self) -> bool:
        return self.e < -1.0


def estimate_elasticity(prices: Sequence[float], quantities: Sequence[float]) -> Elasticity:
    if len(prices) != len(quantities) or len(prices) < 3:
        raise ValueError("need >= 3 paired observations")
    if min(prices) <= 0 or min(quantities) <= 0:
        raise ValueError("prices and quantities must be positive")
    x = [math.log(p) for p in prices]
    y = [math.log(q) for q in quantities]
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    if sxx == 0:
        raise ValueError("no price variation: elasticity not identified")
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    e = sxy / sxx
    a0 = my - e * mx
    sse = sum((b - a0 - e * a) ** 2 for a, b in zip(x, y))
    sst = sum((b - my) ** 2 for b in y)
    se = math.sqrt(sse / (n - 2) / sxx)
    t = _T975[n - 3] if n - 2 <= 30 else 1.96
    return Elasticity(e, a0, se, 1 - sse / sst if sst else 1.0, (e - t * se, e + t * se), n)


def optimal_quote(cost: float, e: float) -> float:
    if e >= -1.0:
        raise ValueError("demand is inelastic (e >= -1): no finite profit-maximising price")
    return cost * e / (1.0 + e)


def yield_elasticity_of_price(modified_duration: float, y: float) -> float:
    return -modified_duration * y
