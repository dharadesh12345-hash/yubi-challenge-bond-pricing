import random
from datetime import date, timedelta
from fractions import Fraction as F

import pytest
from hypothesis import given, settings, strategies as st

from bondengine import (Bond, BusinessDay, Calendar, DayCount, accrued_interest,
                        cash_flows, price_from_yield, yield_from_clean)
from bondengine.instruments import grid_dates, to_frac
from bondengine.pricing import build_plan
from bondengine.reference import reference_price, reference_yield
from bondengine.batch import price_batch
from bondengine.bench import synth_requests
from bondengine.io import bond_from_dict


def mk(**kw):
    base = dict(issue=date(2020, 1, 15), maturity=date(2030, 1, 15),
                coupon_rate=F(1, 20), frequency=2, day_count=DayCount.THIRTY_360)
    base.update(kw)
    return Bond(**base)


# ---- external anchor -------------------------------------------------------
def test_matches_excel_documented_PRICE_example():
    b = mk(issue=date(2007, 11, 15), maturity=date(2017, 11, 15), coupon_rate=to_frac("0.0575"))
    r = price_from_yield(b, date(2008, 2, 15), "0.065")
    assert r.clean == pytest.approx(94.63436162, abs=1e-8)


def test_matches_excel_documented_YIELD_example():
    b = mk(issue=date(2006, 11, 15), maturity=date(2016, 11, 15), coupon_rate=to_frac("0.0575"))
    r = yield_from_clean(b, date(2008, 2, 15), "95.04287")
    assert r.yield_ == pytest.approx(0.065, abs=1e-7)


# ---- structural invariants -------------------------------------------------
REGULAR = [DayCount.THIRTY_360, DayCount.THIRTY_E_360, DayCount.ACT_ACT_ICMA]


@pytest.mark.parametrize("dc", REGULAR)
@pytest.mark.parametrize("freq", [1, 2, 4, 12])
def test_par_bond_prices_at_100_on_coupon_date(dc, freq):
    # holds only when every regular coupon is exactly rate/f
    b = mk(frequency=freq, day_count=dc, maturity=date(2031, 1, 15))
    settle = grid_dates(b)[3]
    r = price_from_yield(b, settle, b.coupon_rate)
    assert r.accrued == 0
    assert r.clean == pytest.approx(100.0, abs=1e-9)


@pytest.mark.parametrize("dc", [DayCount.ACT_360, DayCount.ACT_365F, DayCount.ACT_ACT_ISDA])
def test_actual_day_conventions_are_not_par_but_match_exact_model(dc):
    # coupons = rate * actual_days/basis != rate/f, so par-at-coupon is NOT expected
    b = mk(frequency=2, day_count=dc, maturity=date(2031, 1, 15))
    settle = grid_dates(b)[3]
    r = price_from_yield(b, settle, b.coupon_rate)
    ref_clean, _, _ = reference_price(b, settle, b.coupon_rate)
    assert abs(r.clean - float(ref_clean)) < 1e-9
    assert abs(r.clean - 100) < 1.0
    if dc is DayCount.ACT_360:
        assert r.clean > 100          # 365/360 > 1: coupons systematically larger


def test_clean_plus_accrued_equals_dirty_and_accrued_bounded():
    b = mk()
    d = date(2024, 4, 20)
    r = price_from_yield(b, d, "0.06")
    assert r.clean + r.accrued == pytest.approx(r.dirty, abs=1e-12)
    assert 0 <= r.accrued <= 100 * float(b.coupon_rate) / 2 + 1e-9


def test_accrued_zero_on_coupon_date_and_full_next_day_minus_one():
    b = mk()
    assert accrued_interest(b, date(2024, 7, 15)) == 0
    assert accrued_interest(b, date(2024, 7, 14)) == pytest.approx(2.5 * 179 / 180, abs=1e-12)


def test_zero_coupon_is_pure_discount():
    b = mk(coupon_rate=F(0), maturity=date(2026, 1, 15), issue=date(2024, 1, 15))
    r = price_from_yield(b, date(2024, 1, 15), "0.04")
    assert r.clean == pytest.approx(100 / 1.02 ** 4, rel=1e-12)
    assert r.macaulay == pytest.approx(2.0, abs=1e-12)


def test_cash_flows_conserve_principal_and_coupons():
    b = mk(amortization=((date(2025, 1, 15), F(30)), (date(2027, 1, 15), F(20))))
    cfs = cash_flows(b, date(2020, 1, 16))
    assert sum(p for _, _, p in cfs) == 100
    # first coupon on full face, later ones on reduced notional
    assert cfs[0][1] == F(5, 2)
    after = [c for d, c, _ in cfs if d > date(2027, 1, 15)]
    assert after[0] == F(100 - 50) * F(1, 20) / 2


def test_price_decreasing_and_convex_in_yield():
    b = mk()
    ys = [i / 1000 for i in range(-10, 150, 5)]
    ps = [price_from_yield(b, date(2024, 3, 3), y).dirty for y in ys]
    assert all(a > c for a, c in zip(ps, ps[1:]))
    sec = [ps[i - 1] - 2 * ps[i] + ps[i + 1] for i in range(1, len(ps) - 1)]
    assert all(s > 0 for s in sec)


def test_analytic_risk_matches_finite_differences():
    b = mk(frequency=4, day_count=DayCount.ACT_ACT_ICMA)
    s, y, h = date(2023, 11, 3), 0.057, 1e-5
    r = price_from_yield(b, s, y)
    up, dn = price_from_yield(b, s, y + h).dirty, price_from_yield(b, s, y - h).dirty
    assert r.dv01 * 1e4 == pytest.approx((up - dn) / (2 * h), rel=1e-7)
    assert r.convexity == pytest.approx((up - 2 * r.dirty + dn) / h ** 2 / r.dirty, rel=1e-4)
    assert r.modified == pytest.approx(r.macaulay / (1 + y / 4), rel=1e-12)


# ---- edge conditions -------------------------------------------------------
def test_eom_schedule_has_no_drift():
    b = mk(issue=date(2023, 8, 31), maturity=date(2028, 8, 31), eom=True)
    g = grid_dates(b)
    assert g[1] == date(2024, 2, 29) and g[2] == date(2024, 8, 31) and g[3] == date(2025, 2, 28)
    b2 = mk(issue=date(2023, 8, 31), maturity=date(2028, 8, 31), eom=False)
    assert grid_dates(b2)[3] == date(2025, 2, 28)       # clamped, but anchored to day 31


def test_leap_day_maturity():
    kw = dict(issue=date(2020, 2, 29), maturity=date(2028, 2, 29), frequency=1)
    # ICMA: every annual coupon is exactly rate -> par at yield == coupon
    b = mk(day_count=DayCount.ACT_ACT_ICMA, **kw)
    assert price_from_yield(b, date(2024, 2, 29), b.coupon_rate).clean == pytest.approx(100.0, abs=1e-9)
    # ISDA: periods holding a leap day differ from 1.0y by 1/365-ish -> near par, exact vs reference
    b = mk(day_count=DayCount.ACT_ACT_ISDA, **kw)
    r = price_from_yield(b, date(2024, 2, 29), b.coupon_rate)
    assert abs(r.clean - float(reference_price(b, date(2024, 2, 29), b.coupon_rate)[0])) < 1e-9
    assert abs(r.clean - 100) < 0.01


def test_short_first_stub_accrues_from_issue():
    b = mk(issue=date(2024, 3, 20), maturity=date(2029, 9, 15),
           day_count=DayCount.ACT_ACT_ICMA)
    p0 = cash_flows(b, date(2024, 3, 20))[0]
    full = to_frac("0.06") * 100 / 2
    assert p0[1] < full                                    # stub coupon is partial
    assert accrued_interest(b, date(2024, 3, 20)) == 0
    assert accrued_interest(b, date(2024, 4, 1)) > 0


def test_payment_date_adjustment_does_not_change_economics():
    cal = Calendar(frozenset({date(2024, 7, 15)}))
    a = mk()
    b = mk(pay_convention=BusinessDay.FOLLOWING, calendar=cal)
    assert price_from_yield(a, date(2024, 3, 1), "0.05").dirty == \
        price_from_yield(b, date(2024, 3, 1), "0.05").dirty
    pd = [d for d, _, _ in cash_flows(b, date(2024, 3, 1))]
    assert pd[0] == date(2024, 7, 16)


@pytest.mark.parametrize("settle", [date(2019, 12, 31), date(2030, 1, 15), date(2031, 1, 1)])
def test_invalid_settlement_rejected(settle):
    with pytest.raises(ValueError):
        price_from_yield(mk(), settle, "0.05")


def test_invalid_terms_rejected():
    with pytest.raises(ValueError): mk(frequency=5)
    with pytest.raises(ValueError): mk(maturity=date(2020, 1, 15))
    with pytest.raises(ValueError): mk(coupon_rate=F(-1, 100))
    with pytest.raises(ValueError): mk(face=F(0))
    with pytest.raises(ValueError): mk(amortization=((date(2025, 1, 15), F(150)),))
    with pytest.raises(ValueError): price_from_yield(mk(), date(2024, 3, 3), -2)


def test_unreachable_prices_rejected_not_garbage():
    with pytest.raises(ValueError): yield_from_clean(mk(), date(2024, 3, 3), "-5")
    with pytest.raises(ValueError): yield_from_clean(mk(), date(2024, 3, 3), "1e9")


def test_decimal_literals_are_exact_not_binary_floats():
    assert to_frac(0.05) == F(1, 20) == to_frac("0.05")


# ---- numerical parity vs 60-digit Decimal reference -------------------------
@pytest.mark.parametrize("r", synth_requests(150, seed=11), ids=lambda r: str(r["id"]))
def test_float_engine_parity_with_decimal_reference(r):
    b = bond_from_dict(r["bond"])
    s = date.fromisoformat(r["settle"])
    res = price_from_yield(b, s, r["yield"])
    clean, dirty, acc = reference_price(b, s, r["yield"])
    assert abs(res.clean - float(clean)) <= 1e-9 * max(1, abs(float(clean)))
    assert abs(res.accrued - float(acc)) <= 1e-12
    if r["id"] % 5:                       # Decimal bisection is slow: every 5th bond
        return
    # solver agrees with independent Decimal bisection
    y2 = yield_from_clean(b, s, f"{res.clean:.10f}").yield_
    y_ref = float(reference_yield(b, s, f"{res.clean:.10f}"))
    assert abs(y2 - y_ref) < 1e-9


# ---- property-based --------------------------------------------------------
bond_st = st.builds(
    lambda iy, tenor, c, f, dc, eom: mk(
        issue=date(iy, 1, 31), maturity=date(iy + tenor, 1, 31), coupon_rate=F(c, 1000),
        frequency=f, day_count=dc, eom=eom),
    st.integers(2000, 2030), st.integers(1, 30), st.integers(0, 120),
    st.sampled_from([1, 2, 4, 12]), st.sampled_from(list(DayCount)), st.booleans())


@settings(max_examples=150, deadline=None)
@given(bond_st, st.floats(-0.01, 0.30), st.integers(0, 10 ** 6))
def test_yield_price_roundtrip(b, y, off):
    life = (b.maturity - b.issue).days
    s = b.issue + timedelta(days=off % (life - 1))
    r = price_from_yield(b, s, repr(y))
    back = yield_from_clean(b, s, repr(r.clean))
    assert back.yield_ == pytest.approx(y, abs=1e-8)
    assert r.dv01 < 0 and r.convexity > 0 and r.modified > 0


@settings(max_examples=100, deadline=None)
@given(bond_st, st.integers(0, 10 ** 6))
def test_schedule_invariants(b, off):
    g = grid_dates(b)
    assert g[-1] == b.maturity and g[0] <= b.issue < g[1]
    assert all(x < y for x, y in zip(g, g[1:]))
    life = (b.maturity - b.issue).days
    s = b.issue + timedelta(days=off % (life - 1))
    plan = build_plan(b, s)
    assert 0 <= float(plan.t[0]) <= 1       # 0 is legal: see 30/360 day-31 test
    assert plan.accrued >= 0
    assert sum(cf for cf in plan.cf_exact) >= b.face


# ---- determinism & batch semantics ------------------------------------------
def test_batch_is_deterministic_order_preserving_and_error_isolating():
    reqs = synth_requests(300, seed=3)
    reqs.insert(5, {"id": "bad", "bond": reqs[0]["bond"], "settle": "2100-01-01", "yield": "0.05"})
    reqs.insert(9, {"id": "bad2", "bond": reqs[0]["bond"], "settle": reqs[0]["settle"]})
    a, b = price_batch(reqs), price_batch(reqs)
    assert a == b
    assert [o["id"] for o in a] == [r["id"] for r in reqs]
    assert "error" in a[5] and "error" in a[9]
    assert sum("error" in o for o in a) == 2
    assert price_batch(reqs, workers=2) == a


def test_ambiguous_request_rejected():
    r = synth_requests(1)[0]
    r["clean_price"] = "100"
    assert "error" in price_batch([r])[0]


def test_30_360_day_31_quirk_full_coupon_accrued_one_day_early():
    # Bond Basis: Jan31->Jul30 and Jan31->Jul31 both count 180 days, so on Jul 30
    # the period is "fully elapsed" (accrued == full coupon, w == 0). Convention-correct.
    b = mk(issue=date(2023, 1, 31), maturity=date(2028, 1, 31), coupon_rate=F(1, 20))
    assert accrued_interest(b, date(2023, 7, 30)) == pytest.approx(2.5, abs=1e-12)
    assert float(build_plan(b, date(2023, 7, 30)).t[0]) == 0.0
    assert price_from_yield(b, date(2023, 7, 30), "0.05").dirty > 0


def test_amortization_dates_must_be_on_schedule():
    with pytest.raises(ValueError):
        mk(amortization=((date(2025, 1, 16), F(10)),))
    with pytest.raises(ValueError):
        mk(amortization=((date(2030, 1, 15), F(10)),))      # maturity repays the remainder


def test_amortized_notional_correct_when_settling_mid_life():
    b = mk(amortization=((date(2025, 1, 15), F(30)), (date(2027, 1, 15), F(20))))
    cfs = cash_flows(b, date(2026, 3, 1))
    assert cfs[0][1] == F(70) * F(1, 20) / 2          # after the first paydown only
    assert sum(p for _, _, p in cfs) == 70
