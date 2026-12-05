"""JSON <-> domain objects."""
from __future__ import annotations

from datetime import date
from fractions import Fraction
from typing import Any, Dict

from .calendars import BusinessDay, Calendar
from .daycount import DayCount
from .instruments import Bond, to_frac


def _date(s: str) -> date:
    return date.fromisoformat(s)


def bond_from_dict(d: Dict[str, Any], calendars: Dict[str, Calendar] | None = None) -> Bond:
    cal = Calendar()
    if d.get("calendar") and calendars:
        cal = calendars[d["calendar"]]
    return Bond(
        issue=_date(d["issue"]),
        maturity=_date(d["maturity"]),
        coupon_rate=to_frac(d["coupon_rate"]),
        frequency=int(d.get("frequency", 2)),
        day_count=DayCount(d.get("day_count", "30/360")),
        face=to_frac(d.get("face", 100)),
        eom=bool(d.get("eom", False)),
        pay_convention=BusinessDay(d.get("pay_convention", "NONE")),
        calendar=cal,
        amortization=tuple((_date(a), to_frac(m)) for a, m in d.get("amortization", [])),
    )


def calendars_from_dict(d: Dict[str, list]) -> Dict[str, Calendar]:
    return {k: Calendar(frozenset(_date(x) for x in v)) for k, v in d.items()}
