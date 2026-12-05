"""Term-sheet model and coupon schedule construction."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from typing import Tuple, Union

from .calendars import BusinessDay, Calendar, add_months
from .daycount import DayCount, year_fraction

Num = Union[int, str, float, Fraction]


def to_frac(x: Num) -> Fraction:
    """Exact decimal interpretation: 0.05 -> 1/20, never the binary float."""
    if isinstance(x, Fraction):
        return x
    if isinstance(x, float):
        return Fraction(repr(x))
    return Fraction(x)


@dataclass(frozen=True)
class Bond:
    issue: date
    maturity: date
    coupon_rate: Fraction                    # annual, e.g. 1/20 == 5%
    frequency: int = 2                       # coupons per year (1,2,3,4,6,12)
    day_count: DayCount = DayCount.THIRTY_360
    face: Fraction = Fraction(100)
    eom: bool = False
    pay_convention: BusinessDay = BusinessDay.NONE
    calendar: Calendar = Calendar()
    # sinking-fund style principal repayments: ((date, amount), ...), the
    # remainder of face is repaid at maturity. Amounts in face currency.
    amortization: Tuple[Tuple[date, Fraction], ...] = ()

    def __post_init__(self):
        if 12 % self.frequency:
            raise ValueError("frequency must divide 12")
        if self.maturity <= self.issue:
            raise ValueError("maturity must be after issue")
        if self.face <= 0:
            raise ValueError("face must be positive")
        if self.coupon_rate < 0:
            raise ValueError("coupon_rate must be >= 0")
        total = sum((a for _, a in self.amortization), Fraction(0))
        if total > self.face or any(a <= 0 for _, a in self.amortization):
            raise ValueError("invalid amortization schedule")
        grid = set(grid_dates(self))
        if any(d not in grid or d >= self.maturity for d, _ in self.amortization):
            raise ValueError("amortization dates must be coupon dates before maturity")


@dataclass(frozen=True)
class Period:
    acc_start: date
    acc_end: date
    ref_start: date          # regular (quasi) period, for ACT/ACT ICMA and stubs
    ref_end: date
    pay_date: date           # business-day adjusted payment date
    notional: Fraction       # outstanding at period start
    coupon: Fraction
    principal: Fraction


def grid_dates(bond: Bond, floor: date | None = None) -> Tuple[date, ...]:
    """Regular coupon grid generated *backwards from maturity* (each date is
    computed from the anchor, never iteratively -> no month-end drift).
    Generation stops at the first grid date <= max(issue, floor)."""
    stop = bond.issue if floor is None else max(bond.issue, floor)
    step = 12 // bond.frequency
    dates = [bond.maturity]
    k = 1
    while True:
        d = add_months(bond.maturity, -k * step, bond.eom)
        dates.append(d)
        if d <= stop:
            break
        k += 1
    return tuple(reversed(dates))


def periods_after(bond: Bond, settle: date) -> Tuple[Period, ...]:
    """Accrual periods whose end is strictly after ``settle`` (the buyer's cash
    flows). Work is proportional to the remaining life, not the original tenor."""
    g = grid_dates(bond, settle)
    amort: dict = {}
    for d, a in bond.amortization:
        amort[d] = amort.get(d, Fraction(0)) + a
    notional = bond.face - sum((a for d, a in amort.items() if d <= g[0]), Fraction(0))
    periods = []
    for i in range(len(g) - 1):
        rs, re = g[i], g[i + 1]
        start = max(rs, bond.issue)
        yf = year_fraction(bond.day_count, start, re, ref_start=rs, ref_end=re,
                           freq=bond.frequency)
        last = i == len(g) - 2
        principal = notional if last else amort.get(re, Fraction(0))
        periods.append(Period(start, re, rs, re,
                              bond.calendar.adjust(re, bond.pay_convention),
                              notional, notional * bond.coupon_rate * yf, principal))
        notional -= principal
    return tuple(p for p in periods if p.acc_end > settle)
