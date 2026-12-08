"""Open-data screening proxies for Proposition 5 (dependency).

1. EU-wide contract modifications for IT services and software, and the share that is
   justified as additional services from the original contractor because a change of
   contractor is not possible (eForms BT-200 code 'add-wss', Directive 2014/24/EU Art. 72(1)(b)).
2. Swedish renewal prices: for successive awards by the same buyer in the same CPV group,
   the change in award value in real terms (deflated by the services producer price index
   for computer programming, NACE J62), compared between re-awards to the incumbent and
   awards to a new supplier, and between buyers with more and less in-house IT hiring.
Both are screening evidence. Award values also change with scope and volume.
"""
from __future__ import annotations

import datetime as dt
import statistics as st
from collections import defaultdict

from .p4 import _half, _digits


def modifications(notices):
    by = defaultdict(lambda: {"all": 0, "add_wss": 0, "se_all": 0, "se_add_wss": 0})
    for n in notices:
        h = _half(n["publication-date"])
        reasons = set(n.get("BT-200-Contract") or [])
        se = "SWE" in (n.get("buyer-country") or [])
        r = by[h]
        r["all"] += 1
        r["se_all"] += se
        if "add-wss" in reasons:
            r["add_wss"] += 1
            r["se_add_wss"] += se
    return [{"period": h, "modifications": v["all"], "add_wss": v["add_wss"],
             "add_wss_share_pct": round(100 * v["add_wss"] / v["all"], 1) if v["all"] else None,
             "sweden_modifications": v["se_all"], "sweden_add_wss": v["se_add_wss"]}
            for h, v in sorted(by.items())]


def sppi(snapshot, geo="SE"):
    """Quarter label -> index (2021 = 100)."""
    j = snapshot["data"]
    ids, size, dims = j["id"], j["size"], j["dimension"]
    idx = {d: dims[d]["category"]["index"] for d in ids}
    out = {}
    for t, ti in idx["time"].items():
        pos = 0
        for d, n in zip(ids, size):
            i = ti if d == "time" else (idx[d][geo] if d == "geo" else 0)
            pos = pos * n + i
        v = j["value"].get(str(pos))
        if v is not None:
            out[t] = v
    return out


def _q(date):
    d = dt.date.fromisoformat(date[:10])
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def _value(n):
    v = n.get("total-value")
    v = v[0] if isinstance(v, list) else v
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def renewal_prices(notices, price_index, comp=None, same_round_days=120, min_gap_days=270):
    """Real value ratio of successive awards (same buyer and CPV group), by type of successor.

    Notices within same_round_days of each other are treated as the same procurement round, and
    only awards at least min_gap_days apart are compared, which approximates a renewal cycle."""
    from .p4 import AWARD_TYPES, _cpv_group
    last = {}
    pairs = []
    rows = sorted((n for n in notices if n.get("notice-type") in AWARD_TYPES), key=lambda n: n["publication-date"])
    for n in rows:
        buyers = [_digits(b) for b in (n.get("organisation-identifier-buyer") or [])]
        winners = {_digits(w) for w in (n.get("winner-identifier") or []) if _digits(w)}
        val = _value(n)
        if not buyers or not winners or not val or val <= 0:
            continue
        key = (buyers[0], _cpv_group(n.get("classification-cpv")))
        q = _q(n["publication-date"])
        d = dt.date.fromisoformat(n["publication-date"][:10])
        if key in last and (d - last[key][3]).days < same_round_days:
            continue   # same procurement round (several notices or lots): keep the first as reference
        if key in last and (d - last[key][3]).days >= min_gap_days:
            pv, pq, pw, _ = last[key]
            p0, p1 = price_index.get(pq), price_index.get(q) or price_index.get(max(price_index))
            if p0 and p1:
                ratio = (val / pv) / (p1 / p0)
                if 0.1 <= ratio <= 10:   # trim pairs that are clearly different in scope
                    pairs.append({"buyer": key[0], "incumbent": bool(pw & winners), "ratio": ratio,
                                  "date": n["publication-date"][:10]})
        last[key] = (val, q, winners, d)

    def summ(xs):
        r = [x["ratio"] for x in xs]
        return {"n": len(r), "median_real_ratio": round(st.median(r), 3) if r else None}

    out = {"incumbent": summ([p for p in pairs if p["incumbent"]]),
           "new_supplier": summ([p for p in pairs if not p["incumbent"]])}
    if comp:
        inc = [p for p in pairs if p["incumbent"] and p["buyer"].startswith("2")]
        if inc:
            per_buyer = defaultdict(int)
            for p in inc:
                per_buyer[p["buyer"]] += 1
            med = st.median(comp.get(b, 0) for b in per_buyer)
            out["incumbent_high_competence"] = summ([p for p in inc if comp.get(p["buyer"], 0) > med])
            out["incumbent_low_competence"] = summ([p for p in inc if comp.get(p["buyer"], 0) <= med])
    return out
