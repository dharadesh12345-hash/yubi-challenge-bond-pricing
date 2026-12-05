"""Business-day calendars, conventions and month arithmetic."""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from typing import FrozenSet


class BusinessDay(str, Enum):
    NONE = "NONE"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


@dataclass(frozen=True)
class Calendar:
    """Weekends (Sat/Sun) plus an explicit holiday set."""
    holidays: FrozenSet[date] = field(default_factory=frozenset)

    def is_business_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def adjust(self, d: date, conv: BusinessDay) -> date:
        if conv is BusinessDay.NONE or self.is_business_day(d):
            return d
        if conv is BusinessDay.FOLLOWING:
            return self._roll(d, 1)
        if conv is BusinessDay.PRECEDING:
            return self._roll(d, -1)
        if conv is BusinessDay.MODIFIED_FOLLOWING:
            r = self._roll(d, 1)
            return r if r.month == d.month else self._roll(d, -1)
        raise ValueError(conv)

    def _roll(self, d: date, step: int) -> date:
        while not self.is_business_day(d):
            d += timedelta(days=step)
        return d


def last_dom(y: int, m: int) -> int:
    return calendar.monthrange(y, m)[1]


def add_months(d: date, n: int, eom: bool = False) -> date:
    """d shifted by n months. Day is clamped to month length; with ``eom`` an
    end-of-month anchor stays end-of-month (Feb 28 -> Aug 31)."""
    idx = d.year * 12 + (d.month - 1) + n
    y, m = divmod(idx, 12)
    m += 1
    ld = last_dom(y, m)
    if eom and d.day == last_dom(d.year, d.month):
        return date(y, m, ld)
    return date(y, m, min(d.day, ld))
