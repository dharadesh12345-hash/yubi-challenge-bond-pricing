from __future__ import annotations

import argparse
import json
import sys

from .batch import price_batch
from .bench import run_bench
from .elasticity import estimate_elasticity, optimal_quote
from .io import bond_from_dict
from .pricing import price_from_yield


def _table(rows):
    hdr = f"{'id':<32}{'yield %':>9}{'clean':>11}{'accrued':>10}{'dirty':>11}{'modDur':>8}{'DV01':>9}"
    print(hdr); print("-" * len(hdr))
    for r in rows:
        if "error" in r:
            print(f"{str(r['id']):<32}  ERROR  {r['error']}")
        else:
            print(f"{str(r['id']):<32}{r['yield_']*100:>9.4f}{r['clean']:>11.6f}"
                  f"{r['accrued']:>10.6f}{r['dirty']:>11.6f}{r['modified']:>8.3f}{r['dv01']:>9.5f}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bondengine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("price", help="price a JSON file of requests")
    p.add_argument("input"); p.add_argument("--output")
    p.add_argument("--workers", type=int, default=1)
    b = sub.add_parser("bench"); b.add_argument("-n", type=int, default=20000)
    b.add_argument("--workers", type=int, default=1)
    d = sub.add_parser("demo", help="end-to-end run on sample data")
    d.add_argument("--input", default="data/sample_bonds.json")
    d.add_argument("-n", type=int, default=20000)
    a = ap.parse_args(argv)

    if a.cmd in ("price", "demo"):
        doc = json.load(open(a.input))
        rows = price_batch(doc["requests"], doc.get("calendars"), getattr(a, "workers", 1))
        _table(rows)
        if getattr(a, "output", None):
            json.dump(rows, open(a.output, "w"), indent=2)
    if a.cmd == "demo":
        obs = doc["demand_observations"]
        e = estimate_elasticity(obs["price"], obs["qty"])
        print(f"\nDemand elasticity e={e.e:.3f} (95% CI {e.ci95[0]:.3f}..{e.ci95[1]:.3f}), "
              f"R2={e.r2:.3f}, n={e.n}, {'elastic' if e.elastic else 'inelastic'}")
        if e.elastic:
            print(f"Profit-max quote for cost 97.50: {optimal_quote(97.5, e.e):.3f}")
        print("\nBenchmark (synthetic, seed=7):")
        print(json.dumps(run_bench(a.n), indent=2))
    if a.cmd == "bench":
        print(json.dumps(run_bench(a.n, a.workers), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
