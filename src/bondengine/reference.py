"""Arbitrary-precision reference model (Decimal, 60 digits) used to prove the float
fast path matches to ~1e-10 relative. Shares the exact-Fraction cash flows."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction

from .instruments import Bond, Num, to_frac
from .pricing import Plan, build_plan

PREC = 60


def _d(x: Fraction) -> Decimal:
    return Decimal(x.numerator) / Decimal(x.denominator)


def _dirty(plan: Plan, y: Decimal) -> Decimal:
    base = 1 + y / plan.freq
    total = Decimal(0)
    for c, t in zip(plan.cf_exact, plan.t):
        total += _d(c) * base ** (-_d(t))
    return total * _d(plan.scale_exact)


def reference_price(bond: Bond, settle: date, y: Num):
    plan = build_plan(bond, settle)
    with localcontext() as ctx:
        ctx.prec = PREC
        yd = _d(to_frac(y))
        dirty = _dirty(plan, yd)
        acc = _d(plan.accrued_exact)
        return dirty - acc, dirty, acc


def reference_yield(bond: Bond, settle: date, clean: Num) -> Decimal:
    """Bisection in Decimal to 1e-30 (independent of the Newton code path)."""
    plan = build_plan(bond, settle)
    with localcontext() as ctx:
        ctx.prec = PREC
        target = _d(to_frac(clean)) + _d(plan.accrued_exact)
        lo, hi = Decimal("-0.5"), Decimal(20)
        for _ in range(110):
            mid = (lo + hi) / 2
            if _dirty(plan, mid) > target:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
