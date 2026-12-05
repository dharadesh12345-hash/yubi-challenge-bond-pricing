"""Deterministic synthetic workload + latency/throughput benchmark."""
from __future__ import annotations

import random
import statistics
import time
from datetime import date, timedelta
from typing import Any, Dict, List

from .batch import price_batch, price_one
from .io import bond_from_dict
from .pricing import build_plan

DCS = ["ACT/360", "ACT/365F", "30/360", "30E/360", "ACT/ACT ISDA", "ACT/ACT ICMA"]


def synth_requests(n: int, seed: int = 7) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    reqs = []
    for i in range(n):
        issue = date(2005, 1, 1) + timedelta(days=rng.randrange(0, 365 * 18))
        tenor = rng.choice([1, 2, 3, 5, 7, 10, 15, 20, 30])
        mat = date(issue.year + tenor, issue.month, min(issue.day, 28))
        freq = rng.choice([1, 2, 4, 12])
        life = (mat - issue).days
        settle = issue + timedelta(days=rng.randrange(0, life - 1))
        bond = {"issue": issue.isoformat(), "maturity": mat.isoformat(),
                "coupon_rate": f"{rng.uniform(0, 0.11):.4f}", "frequency": freq,
                "day_count": rng.choice(DCS), "eom": rng.random() < 0.2}
        r = {"id": i, "bond": bond, "settle": settle.isoformat()}
        r["yield"] = f"{rng.uniform(-0.005, 0.14):.5f}"
        reqs.append(r)
    return reqs


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def run_bench(n: int = 20000, workers: int = 1) -> Dict[str, Any]:
    reqs = synth_requests(n)
    price_batch(reqs[:200])                     # import / allocator warm-up
    build_plan.cache_clear()

    # cold: every bond/plan built from scratch (worst case)
    lat = []
    t0 = time.perf_counter()
    for r in reqs:
        s = time.perf_counter()
        price_one(r)
        lat.append((time.perf_counter() - s) * 1e6)
    cold = time.perf_counter() - t0

    # warm: yield-curve scenario re-pricing of the same book (plans cached)
    t0 = time.perf_counter()
    out = price_batch(reqs)
    warm = time.perf_counter() - t0

    # price -> yield (solver) on the priced book
    rev = [{"id": r["id"], "bond": r["bond"], "settle": r["settle"],
            "clean_price": o["clean"]} for r, o in zip(reqs, out) if "clean" in o]
    lat2 = []
    t0 = time.perf_counter()
    for r in rev:
        s = time.perf_counter()
        price_one(r)
        lat2.append((time.perf_counter() - s) * 1e6)
    solve = time.perf_counter() - t0
    # round trip accuracy
    back = price_batch(rev)
    err = max(abs(float(r["yield"]) - b["yield_"]) for r, b in zip(reqs, back) if "yield_" in b)

    # kernel only: cached plan, 20y semi-annual (40 cash flows), price + full risk
    from datetime import date as _d
    from fractions import Fraction as _F
    from .instruments import Bond
    from .pricing import price_from_yield, yield_from_clean
    kb = Bond(_d(2020, 1, 15), _d(2040, 1, 15), _F(1, 20))
    ks = _d(2024, 3, 3)
    price_from_yield(kb, ks, "0.05")
    m = 20000
    t0 = time.perf_counter()
    for i in range(m):
        price_from_yield(kb, ks, 0.03 + (i % 100) * 1e-4)
    k_price = (time.perf_counter() - t0) / m * 1e6
    t0 = time.perf_counter()
    for i in range(m // 4):
        yield_from_clean(kb, ks, 95.0 + (i % 100) * 0.1)
    k_yield = (time.perf_counter() - t0) / (m // 4) * 1e6

    res = {
        "kernel_price_plus_risk_us": round(k_price, 1),
        "kernel_yield_solve_us": round(k_yield, 1),
        "n": n, "errors": sum("error" in o for o in out),
        "cold_price_per_s": round(n / cold), "cold_p50_us": round(_pct(lat, .5), 1),
        "cold_p99_us": round(_pct(lat, .99), 1),
        "warm_price_per_s": round(n / warm),
        "yield_solve_per_s": round(len(rev) / solve),
        "yield_p50_us": round(_pct(lat2, .5), 1), "yield_p99_us": round(_pct(lat2, .99), 1),
        "yield_roundtrip_max_abs_err": err,
    }
    if workers > 1:
        t0 = time.perf_counter()
        par = price_batch(reqs, workers=workers)
        res[f"parallel_{workers}w_price_per_s"] = round(n / (time.perf_counter() - t0))
        res["parallel_identical_to_serial"] = (par == out)
    return res
