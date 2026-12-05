"""Price / yield / risk engine (street convention, periodic compounding at the
coupon frequency, fractional first period).

    Dirty = sum_k CF_k * (1 + y/f)^-(w + k),   w = 1 - accrued_fraction

Hot path is pure-float over a pre-built, cached ``Plan``; the exact-rational
plan is kept so the Decimal reference model (reference.py) shares every input.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from functools import lru_cache
from typing import List, Tuple

from .daycount import year_fraction
from .instruments import Bond, Num, periods_after, to_frac


@dataclass(frozen=True)
class Plan:
    freq: int
    scale: float                     # converts to "per 100 of original face"
    scale_exact: Fraction
    cf: Tuple[float, ...]
    cf_exact: Tuple[Fraction, ...]
    t: Tuple[Fraction, ...]          # exponents in coupon periods (w + k), exact
    t0: float
    accrued: float                   # per 100 face
    accrued_exact: Fraction          # per 100 face
    coupon_rate: float


@lru_cache(maxsize=65536)
def build_plan(bond: Bond, settle: date) -> Plan:
    if settle < bond.issue:
        raise ValueError("settlement before issue date")
    if settle >= bond.maturity:
        raise ValueError("settlement on/after maturity")
    periods = periods_after(bond, settle)
    p0 = periods[0]
    kw = dict(ref_start=p0.ref_start, ref_end=p0.ref_end, freq=bond.frequency)
    elapsed = (year_fraction(bond.day_count, p0.acc_start, settle, **kw)
               / year_fraction(bond.day_count, p0.acc_start, p0.acc_end, **kw))
    scale = Fraction(100) / bond.face
    cfs = tuple((p.coupon + p.principal) for p in periods)
    w = 1 - elapsed
    t = tuple(w + k for k in range(len(periods)))
    acc = p0.coupon * elapsed * scale
    return Plan(bond.frequency, float(scale), scale, tuple(float(c) for c in cfs),
                cfs, t, float(w), float(acc), acc, float(bond.coupon_rate))


def _dirty_raw(plan: Plan, y: float) -> float:
    base = 1.0 + y / plan.freq
    v = 1.0 / base
    disc = v ** plan.t0
    total = 0.0
    for c in plan.cf:
        total += c * disc
        disc *= v
    return total * plan.scale


def _derivs(plan: Plan, y: float) -> Tuple[float, float, float, float]:
    """dirty, dP/dy, d2P/dy2, sum(cf*t*disc) (all per 100 face)."""
    f = plan.freq
    v = 1.0 / (1.0 + y / f)
    disc = v ** plan.t0
    t = plan.t0
    p = d1 = d2 = mac = 0.0
    for c in plan.cf:
        cd = c * disc
        p += cd
        d1 += cd * t
        d2 += cd * t * (t + 1.0)
        t += 1.0
        disc *= v
    s = plan.scale
    return p * s, -s * d1 * v / f, s * d2 * v * v / (f * f), d1 * s


@dataclass(frozen=True)
class Result:
    yield_: float
    clean: float
    dirty: float
    accrued: float
    macaulay: float       # years
    modified: float       # years
    convexity: float
    dv01: float           # price change per 1bp (per 100 face)


def price_from_yield(bond: Bond, settle: date, y: Num) -> Result:
    plan = build_plan(bond, settle)
    yf = float(to_frac(y))
    if yf <= -plan.freq:
        raise ValueError("yield must exceed -frequency (discount factor undefined)")
    dirty, d1, d2, wsum = _derivs(plan, yf)
    mod = -d1 / dirty
    mac = (wsum / dirty) / plan.freq * 1.0   # sum(cf*t*disc)/P periods -> years
    return Result(yf, dirty - plan.accrued, dirty, plan.accrued, mac, mod,
                  d2 / dirty, d1 * 1e-4)


def accrued_interest(bond: Bond, settle: date) -> float:
    return build_plan(bond, settle).accrued


def _safe(plan: Plan, y: float) -> float:
    try:
        return _dirty_raw(plan, y)
    except OverflowError:
        return float("inf")


def yield_from_clean(bond: Bond, settle: date, clean: Num, tol: float = 1e-13) -> Result:
    """Safeguarded Newton (bracketed, bisection fallback). Dirty price is strictly
    decreasing and convex in y on (-f, inf) so the root, when it exists, is unique."""
    plan = build_plan(bond, settle)
    target = float(to_frac(clean)) + plan.accrued
    if target <= 0:
        raise ValueError("dirty price must be positive")
    f = plan.freq
    lo, hi = -0.02, 0.5
    n = 0
    while _safe(plan, lo) < target:
        lo = lo * 2 - 0.01
        n += 1
        if lo <= -0.9 * f or n > 40:
            raise ValueError("no yield reproduces this price (too high)")
    while _safe(plan, hi) > target:
        hi *= 2
        if hi > 1e4:
            raise ValueError("no yield reproduces this price (too low)")
    y = min(max(plan.coupon_rate, lo), hi)
    for _ in range(200):
        p, d1, _, _ = _derivs(plan, y)
        err = p - target
        if err > 0:
            lo = y
        else:
            hi = y
        if abs(err) < tol * max(1.0, target):
            break
        yn = y - err / d1 if d1 else (lo + hi) / 2
        if not (lo < yn < hi):
            yn = (lo + hi) / 2
        if abs(yn - y) < 1e-16:
            y = yn
            break
        y = yn
    return price_from_yield(bond, settle, y)


def cash_flows(bond: Bond, settle: date) -> List[Tuple[date, Fraction, Fraction]]:
    """Outstanding (pay_date, coupon, principal) after ``settle``."""
    return [(p.pay_date, p.coupon, p.principal)
            for p in periods_after(bond, settle)]
