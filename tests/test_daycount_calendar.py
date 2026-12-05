from datetime import date
from fractions import Fraction as F

import pytest

from bondengine.calendars import BusinessDay, Calendar, add_months
from bondengine.daycount import DayCount as D, year_fraction as yf


def test_act_conventions_exact():
    assert yf(D.ACT_360, date(2024, 1, 1), date(2024, 7, 1)) == F(182, 360)
    assert yf(D.ACT_365F, date(2024, 1, 1), date(2025, 1, 1)) == F(366, 365)


def test_30_360_bond_basis_rules():
    # D1=31 -> 30 ; D2=31 only clipped if D1 (adjusted) is 30
    assert yf(D.THIRTY_360, date(2024, 1, 31), date(2024, 3, 31)) == F(60, 360)
    assert yf(D.THIRTY_360, date(2024, 1, 30), date(2024, 3, 31)) == F(60, 360)
    assert yf(D.THIRTY_360, date(2024, 1, 15), date(2024, 3, 31)) == F(76, 360)
    assert yf(D.THIRTY_E_360, date(2024, 1, 15), date(2024, 3, 31)) == F(75, 360)


def test_act_act_isda_spans_leap_boundary():
    v = yf(D.ACT_ACT_ISDA, date(2023, 7, 1), date(2024, 7, 1))
    assert v == F(184, 365) + F(182, 366)
    assert yf(D.ACT_ACT_ISDA, date(2023, 1, 1), date(2025, 1, 1)) == F(1) + F(366, 366)


def test_act_act_icma_regular_period_is_exactly_one_over_f():
    for f, a, b in [(2, date(2024, 2, 29), date(2024, 8, 29)),
                    (4, date(2023, 12, 31), date(2024, 3, 31))]:
        assert yf(D.ACT_ACT_ICMA, a, b, ref_start=a, ref_end=b, freq=f) == F(1, f)


def test_icma_requires_reference_and_rejects_outside():
    with pytest.raises(ValueError):
        yf(D.ACT_ACT_ICMA, date(2024, 1, 1), date(2024, 2, 1))
    with pytest.raises(ValueError):
        yf(D.ACT_ACT_ICMA, date(2024, 1, 1), date(2024, 9, 1),
           ref_start=date(2024, 1, 1), ref_end=date(2024, 7, 1), freq=2)


def test_reversed_dates_rejected():
    with pytest.raises(ValueError):
        yf(D.ACT_360, date(2024, 2, 1), date(2024, 1, 1))


def test_add_months_eom_and_clamp():
    assert add_months(date(2024, 8, 31), -6, eom=True) == date(2024, 2, 29)
    assert add_months(date(2024, 2, 29), 6, eom=True) == date(2024, 8, 31)
    assert add_months(date(2024, 2, 29), 6, eom=False) == date(2024, 8, 29)
    assert add_months(date(2024, 8, 31), -6, eom=False) == date(2024, 2, 29)
    assert add_months(date(2023, 12, 15), 2) == date(2024, 2, 15)


def test_business_day_conventions():
    cal = Calendar(frozenset({date(2025, 1, 31)}))     # Fri holiday
    sat = date(2025, 3, 29)
    assert cal.adjust(sat, BusinessDay.FOLLOWING) == date(2025, 3, 31)
    assert cal.adjust(sat, BusinessDay.PRECEDING) == date(2025, 3, 28)
    # Sat 2025-05-31: following would cross into June -> modified rolls back
    assert cal.adjust(date(2025, 5, 31), BusinessDay.MODIFIED_FOLLOWING) == date(2025, 5, 30)
    assert cal.adjust(date(2025, 1, 31), BusinessDay.FOLLOWING) == date(2025, 2, 3)
    assert cal.adjust(sat, BusinessDay.NONE) == sat
