"""Open-data screening proxies for Proposition 4 (coupling).

All proxies come from TED contract notices for Swedish buyers in CPV divisions 72
(IT services) and 48 (software), and from public employers' IT job ads. They are
screening evidence: they can show whether the pattern P4 predicts appears, but they
cannot isolate the mechanism. eForms fields used here exist from late 2023 onward.
"""
from __future__ import annotations

import datetime as dt
import re
import statistics as st
from collections import defaultdict

AWARD_TYPES = {"can-standard", "can-social", "can-desg", "veat", "can-tran"}
# justifications that state that only the existing or a single supplier can deliver
LOCKIN_JUSTIFICATIONS = {"technical", "exclusive", "other-exclusive", "additional", "repetition"}


def _digits(x):
    return re.sub(r"\D", "", str(x or ""))


def _half(date: str) -> str:
    d = dt.date.fromisoformat(date[:10])
    return f"{d.year}H{1 if d.month <= 6 else 2}"


def _cpv_group(cpvs):
    c = (cpvs or [""])[0]
    return c[:3]   # e.g. 722 software programming and consultancy, 482 network software


def awards(notices):
    out = []
    for n in notices:
        if n.get("notice-type") not in AWARD_TYPES:
            continue
        buyers = [_digits(b) for b in (n.get("organisation-identifier-buyer") or [])]
        bids = []
        for v in n.get("BT-759-LotResult") or []:
            try:
                bids.append(int(v))
            except (TypeError, ValueError):
                pass
        out.append({
            "date": n["publication-date"][:10], "half": _half(n["publication-date"]),
            "type": n.get("notice-type"), "buyer": buyers[0] if buyers else None,
            "cpv": _cpv_group(n.get("classification-cpv")),
            "winners": {_digits(w) for w in (n.get("winner-identifier") or []) if _digits(w)},
            "bids": bids, "justification": set(n.get("BT-136-Procedure") or []),
        })
    return sorted(out, key=lambda a: a["date"])


def incumbent_flags(aw):
    """For each award, whether a winner of the buyer's previous award in the same CPV group won again."""
    last = {}
    for a in aw:
        key = (a["buyer"], a["cpv"])
        if a["buyer"] and a["winners"]:
            prev = last.get(key)
            a["repeat"] = None if prev is None else bool(prev & a["winners"])
            last[key] = a["winners"]
        else:
            a["repeat"] = None
    return aw


def series(aw):
    by = defaultdict(list)
    for a in aw:
        if a["date"] >= "2024-01-01":
            by[a["half"]].append(a)
    rows = []
    for h in sorted(by):
        xs = by[h]
        lots = [b for a in xs for b in a["bids"]]
        rep = [a["repeat"] for a in xs if a["repeat"] is not None]
        lock = sum(1 for a in xs if a["justification"] & LOCKIN_JUSTIFICATIONS)
        rows.append({
            "period": h, "awards": len(xs),
            "lockin_direct_awards": lock,
            "lockin_share_pct": round(100 * lock / len(xs), 2) if xs else None,
            "single_bid_share_pct": round(100 * sum(1 for b in lots if b == 1) / len(lots), 1) if lots else None,
            "median_bids": st.median(lots) if lots else None,
            "incumbent_rewin_pct": round(100 * sum(rep) / len(rep), 1) if len(rep) >= 10 else None,
            "n_repeat_pairs": len(rep),
        })
    return rows


def competence(jobtech_snapshot, until="2024-12"):
    """Public IT job ads per organization in the baseline period."""
    c = defaultdict(int)
    for m in jobtech_snapshot or []:
        if m["month"] <= until:
            for org, n in m["ads_by_org"].items():
                c[_digits(org)] += n
    return c


def divergence(aw, comp, min_awards=3):
    """Compare buyers with high and low in-house IT hiring (ads per award, baseline period)."""
    per = defaultdict(list)
    for a in aw:
        if a["buyer"] and a["buyer"].startswith("2") and a["date"] >= "2024-01-01":
            per[a["buyer"]].append(a)
    rows = []
    for b, xs in per.items():
        if len(xs) < min_awards:
            continue
        lots = [x for a in xs for x in a["bids"]]
        rep = [a["repeat"] for a in xs if a["repeat"] is not None]
        rows.append({"buyer": b, "awards": len(xs), "ads": comp.get(b, 0),
                     "intensity": comp.get(b, 0) / len(xs),
                     "lockin": sum(1 for a in xs if a["justification"] & LOCKIN_JUSTIFICATIONS) / len(xs),
                     "single": (sum(1 for x in lots if x == 1) / len(lots)) if lots else None,
                     "repeat": (sum(rep) / len(rep)) if rep else None})
    if len(rows) < 10:
        return {"n_buyers": len(rows), "note": "too few buyers"}
    med = st.median(r["intensity"] for r in rows)
    hi = [r for r in rows if r["intensity"] > med]
    lo = [r for r in rows if r["intensity"] <= med]

    def avg(rs, k):
        v = [r[k] for r in rs if r[k] is not None]
        return round(100 * st.mean(v), 1) if v else None

    return {"n_buyers": len(rows), "split": "median IT job ads per award, 2023 to 2024",
            "high_competence": {"n": len(hi), "lockin_pct": avg(hi, "lockin"), "single_bid_pct": avg(hi, "single"),
                                "incumbent_rewin_pct": avg(hi, "repeat")},
            "low_competence": {"n": len(lo), "lockin_pct": avg(lo, "lockin"), "single_bid_pct": avg(lo, "single"),
                               "incumbent_rewin_pct": avg(lo, "repeat")}}


def public_it_ads(jobtech_snapshot):
    return [{"period": m["month"], "value": sum(m["ads_by_org"].values())} for m in (jobtech_snapshot or [])]
