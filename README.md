# Yubi Challenge – Problem 1: High-Precision Bond Pricing Engine

Deterministic, stdlib-only bond pricing: day counts, schedules, price⇄yield, risk, elasticity.

## Run (one command, ~15 s)
```bash
make run                               # local (Python 3.12)
docker build -t yubi-bond . && docker run --rm yubi-bond   # container
```
Prints a priced sample book (`data/sample_bonds.json`, incl. an invalid row), the demand-elasticity fit, and a 20k-bond benchmark.

Other commands: `make test` (203 tests, ~12 s) · `make bench` · `python -m bondengine price book.json --output out.json [--workers N]`

## Execution flow
```
JSON request ─► io.bond_from_dict ─► Bond (frozen, exact Fractions)
   ─► instruments.periods_after   (grid backwards from maturity, stops at settlement)
   ─► pricing.build_plan  [lru_cache]  (cash flows, exponents w+k, accrued)
   ─► price_from_yield  |  yield_from_clean (bracketed Newton)
   ─► Result: clean, dirty, accrued, yield, Macaulay, modified, convexity, DV01
reference.py: 60-digit Decimal re-computation from the same exact cash flows (test oracle)
```

## Request format
```json
{"id":"x","settle":"2025-03-10","clean_price":"101.35",          // or "yield":"0.065"
 "bond":{"issue":"2023-06-30","maturity":"2028-06-30","coupon_rate":"0.0925",
         "frequency":4,"day_count":"ACT/365F","eom":true,
         "pay_convention":"MODIFIED_FOLLOWING","calendar":"IN",
         "amortization":[["2027-06-30",25]]}}
```
Day counts: `ACT/360, ACT/365F, 30/360, 30E/360, ACT/ACT ISDA, ACT/ACT ICMA`. Pass numbers as strings to keep them exact.

## Conventions (state these in the defense)
- Quoted prices are per 100 of original face; yields are periodic-compounded at the coupon frequency (street convention).
- Accrual/discount timing uses *unadjusted* dates; business-day rolls only move the payment date.
- A coupon whose period ends on the settlement date belongs to the seller (accrued = 0).
- 30/360 = ISDA "Bond Basis".

## Layout
`src/bondengine/` daycount · calendars · instruments · pricing · reference · elasticity · batch · bench · cli  |  `tests/` unit, edge, property-based (Hypothesis), Decimal-parity, Excel anchors  |  `Dockerfile`, `requirements.txt` (fully pinned; runtime needs none)

## Known limits
No floating-rate, callable/yield-to-worst, ex-coupon periods, or built-in holiday calendars (supply dates). See SUBMISSION.md §7.
