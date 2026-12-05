# Problem 1 – High-Precision Bond Pricing Engine
**Candidate Name:** [DHARA DESHMUKH]
**Institution & Roll Identifier:** [VELLORE INSTITUTE OF TECHNOLOGY, BHOPAL | 23BAI10918]
**GitHub Repository Link:** [https://github.com/dharadesh12345-hash/yubi-challenge-bond-pricing]
**Target Commit Hash:** [9af2339f24181155029c15db5952a13fedbb3b08]

## 1. Problem Definition
Price fixed-income instruments deterministically from term sheets: day-count fractions, coupon schedules (stubs, end-of-month, business-day rolls, amortization), price⇄yield conversion, risk, and price elasticity of demand — fast enough for batch repricing, and exact enough to be audited.

## 2. Solution Approach with Use Case
1. A desk submits JSON requests (term sheet + settlement + yield *or* clean price).
2. Engine builds the schedule, returns clean/dirty/accrued, yield, Macaulay/modified duration, convexity, DV01. Bad rows return an error object; the batch continues.
3. `estimate_elasticity` fits demand from observed (price, size) pairs and `optimal_quote` gives the profit-maximising quote.

**Trade-offs.** *Exact rationals for terms, floats for the hot loop*: every date/coupon is a `Fraction` (0.05 means 1/20, never binary), converted once per bond; the iterative solver runs in float. A 60-digit Decimal reference proves parity. *Street convention* (periodic compounding, fractional first period) over continuous compounding, because it matches market quotes.

## 3. User Interface
CLI (`python -m bondengine price|bench|demo`) with JSON in/out and a summary table. No GUI — out of scope for a deterministic engine.

## 4. System Architecture & Technical Approach
Dirty = Σ CFₖ·(1+y/f)^−(w+k), w = 1 − elapsed/period; clean = dirty − accrued; coupon = notional·rate·yearfrac(period).
- `daycount`: ACT/360, ACT/365F, 30/360 Bond, 30E/360, ACT/ACT ISDA & ICMA (exact Fractions).
- `calendars`: holiday sets, Following/Modified/Preceding; month arithmetic anchored to maturity (no drift).
- `instruments`: schedule generated *backwards from maturity* from the settlement window only, so cost scales with remaining life.
- `pricing`: cached `Plan` per (bond, settle); analytic derivatives (duration, convexity). Yield solver is bracketed Newton with bisection fallback — price is strictly decreasing and convex in y, so the root is unique.
- `elasticity`: log-log OLS with t-based 95% CI; yield elasticity of price = −ModDur·y.
Stdlib-only runtime: nothing to break at container build.

## 5. Invariants, Concurrency & Edge Conditions
Invariants (203 tests incl. property-based): par at yield = coupon on coupon dates (regular-coupon conventions); clean + accrued = dirty; accrued ∈ [0, coupon]; price strictly decreasing/convex in y; analytic DV01/convexity = finite differences; cash flows conserve principal; price→yield→price round-trip < 1e-8; float vs Decimal reference ≤ 1e-9 relative; identical output across runs and across 1 vs N workers, order preserved.
Edge cases: leap-day maturity, EOM drift, short first stub, 30/360 day-31 rules, negative yields, zero coupon, mid-life amortization, holiday rolls (economics unchanged), settlement on/before issue/maturity, unreachable prices, off-schedule amortization dates, ambiguous requests.
External anchors: Excel's documented PRICE (94.63436162) and YIELD (6.5%) examples match.
Concurrency: pure functions, immutable inputs; the only shared state is an `lru_cache` of immutable plans.

## 6. Empirical Benchmarks
Env: shared 1-vCPU Intel Xeon 2.3 GHz, CPython 3.12, 20,000 synthetic bonds (seed 7; tenors 1–30y, freq 1/2/4/12, all six day counts, EOM mix). Numbers vary ±30% run-to-run; re-run `make bench`.

| Metric | Result |
|---|---|
| Kernel, price + full risk, 40 CFs (cached plan) | ~7–9 µs |
| Kernel, yield solve | ~25–35 µs |
| Cold batch (build schedule from JSON), p50 / p99 | ~120–155 µs / ~1.9–2.6 ms |
| Cold throughput | ~2.6–3.6k bonds/s |
| Warm re-pricing incl. JSON parse | ~9–13k/s |
| Yield solve throughput, p99 | ~8–10k/s, ~0.5–0.75 ms |
| Round-trip max |Δy| | 1.4e-11 |

Elasticity demo: ε = −31.1, 95% CI [−34.0, −28.3], R² = 0.99.

## 7. Trade-Off Analysis & Scalability Limits
Exact Fractions were profiled as the dominant cold-build cost (~80% before optimization) but buy auditability. At 10× scale the bottleneck is cold schedule construction (Fraction math, ~100 µs/bond) and GIL-bound Python. Remediation: cache schedules by (maturity, freq, dc, eom) shared across bonds, integer-day arithmetic in the schedule path, move the kernel to NumPy/Rust over cash-flow arrays, shard batches across processes (verified order- and bit-identical), keep Decimal path as the audit oracle. Not covered: floating-rate, callable/YTW, ex-coupon periods, holiday calendars beyond supplied dates.

## 8. AI Assistance Audit Log
Tools: Claude (Anthropic) for design, code and tests. [CHATGPT]
1. **Wrong test assumption.** AI asserted "yield = coupon ⇒ price 100" for all day-counts. It failed for ACT/360 (100.47): coupons are rate×days/360 ≠ rate/f. Diagnosis: the property holds only for regular-coupon conventions; tests now split the cases and check the rest against the Decimal reference.
2. **Over-strict invariant.** AI asserted 0 < w ≤ 1; Hypothesis found 30/360 with a 31st-anchored bond settling on the 30th gives w = 0 (period "fully elapsed", matches Excel). Invariant relaxed, quirk documented in a test.
3. **Silent bug.** Amortization dates off the coupon grid were silently ignored. Now rejected at construction.
