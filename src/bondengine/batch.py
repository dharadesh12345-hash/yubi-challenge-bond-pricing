"""Deterministic batch pricing. One bad row never poisons the batch."""
from __future__ import annotations

import multiprocessing as mp
from dataclasses import asdict
from typing import Any, Dict, List

from datetime import date

from .io import bond_from_dict, calendars_from_dict
from .pricing import price_from_yield, yield_from_clean

_CALS: Dict[str, Any] = {}


def _init(cals):
    _CALS.update(calendars_from_dict(cals) if cals else {})


def price_one(req: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"id": req.get("id")}
    try:
        bond = bond_from_dict(req["bond"], _CALS)
        settle = date.fromisoformat(req["settle"])
        if "yield" in req and "clean_price" in req:
            raise ValueError("give either 'yield' or 'clean_price', not both")
        if "yield" in req:
            r = price_from_yield(bond, settle, req["yield"])
        elif "clean_price" in req:
            r = yield_from_clean(bond, settle, req["clean_price"])
        else:
            raise ValueError("need 'yield' or 'clean_price'")
        out.update(asdict(r))
    except (ValueError, KeyError, ArithmeticError) as e:
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def price_batch(reqs: List[Dict[str, Any]], calendars: Dict[str, list] | None = None,
                workers: int = 1) -> List[Dict[str, Any]]:
    """Results are returned in input order regardless of ``workers``."""
    if workers <= 1:
        _init(calendars)
        return [price_one(r) for r in reqs]
    with mp.get_context("fork").Pool(workers, _init, (calendars,)) as pool:
        return pool.map(price_one, reqs, chunksize=max(1, len(reqs) // (workers * 8)))
