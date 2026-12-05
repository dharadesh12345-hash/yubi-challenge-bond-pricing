"""Day-count conventions. All results are exact ``Fraction`` values so that the
float fast-path and the Decimal reference path start from identical inputs."""
from __future__ import annotations

import calendar
from datetime import date
from enum import Enum
from fractions import Fraction
from typing import Optional


class DayCount(str, Enum):
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    THIRTY_360 = "30/360"          # ISDA 4.16(f) "Bond Basis"
    THIRTY_E_360 = "30E/360"       # Eurobond basis
    ACT_ACT_ISDA = "ACT/ACT ISDA"
    ACT_ACT_ICMA = "ACT/ACT ICMA"


def _is_leap(y: int) -> bool:
    return calendar.isleap(y)


def _days_in_year(y: int) -> int:
    return 366 if _is_leap(y) else 365


def _thirty_360(d1: date, d2: date) -> int:
    a, b = d1.day, d2.day
    if a == 31:
        a = 30
    if b == 31 and a == 30:
        b = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def _thirty_e_360(d1: date, d2: date) -> int:
    a, b = min(d1.day, 30), min(d2.day, 30)
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def _act_act_isda(d1: date, d2: date) -> Fraction:
    if d1.year == d2.year:
        return Fraction((d2 - d1).days, _days_in_year(d1.year))
    first = (date(d1.year + 1, 1, 1) - d1).days
    last = (d2 - date(d2.year, 1, 1)).days
    return (Fraction(first, _days_in_year(d1.year))
            + (d2.year - d1.year - 1)
            + Fraction(last, _days_in_year(d2.year)))


def year_fraction(dc: DayCount, d1: date, d2: date, *,
                  ref_start: Optional[date] = None,
                  ref_end: Optional[date] = None,
                  freq: Optional[int] = None) -> Fraction:
    """Year fraction between d1 <= d2 (exact).

    ACT/ACT ICMA needs the reference (regular) coupon period containing the
    interval plus the coupon frequency; d1..d2 must lie inside it.
    """
    if d2 < d1:
        raise ValueError(f"d2 {d2} before d1 {d1}")
    if dc is DayCount.ACT_360:
        return Fraction((d2 - d1).days, 360)
    if dc is DayCount.ACT_365F:
        return Fraction((d2 - d1).days, 365)
    if dc is DayCount.THIRTY_360:
        return Fraction(_thirty_360(d1, d2), 360)
    if dc is DayCount.THIRTY_E_360:
        return Fraction(_thirty_e_360(d1, d2), 360)
    if dc is DayCount.ACT_ACT_ISDA:
        return _act_act_isda(d1, d2)
    if dc is DayCount.ACT_ACT_ICMA:
        if ref_start is None or ref_end is None or not freq:
            raise ValueError("ACT/ACT ICMA requires ref_start, ref_end, freq")
        if d1 < ref_start or d2 > ref_end:
            raise ValueError("interval outside ICMA reference period")
        return Fraction((d2 - d1).days, freq * (ref_end - ref_start).days)
    raise ValueError(f"unknown day count {dc}")
