"""P3 screening proxies on open data: do provider launches follow usage growth, and do providers gain share after entry?

Targeting: occupational shares of Claude usage from the Anthropic Economic Index (task shares mapped to SOC major
groups) against a hand-coded log of first-party launches (config/provider_events.csv).
Squeeze: provider share of npm downloads within developer-tool categories.
"""
from __future__ import annotations

import csv
import datetime as dt
import math
from collections import defaultdict

SOC_MAJOR = {
    "11": "Management", "13": "Business and financial operations", "15": "Computer and mathematical",
    "17": "Architecture and engineering", "19": "Life, physical and social science",
    "21": "Community and social service", "23": "Legal", "25": "Educational instruction and library",
    "27": "Arts, design, entertainment, sports and media", "29": "Healthcare practitioners and technical",
    "31": "Healthcare support", "33": "Protective service", "35": "Food preparation and serving",
    "37": "Building and grounds cleaning and maintenance", "39": "Personal care and service",
    "41": "Sales and related", "43": "Office and administrative support", "45": "Farming, fishing and forestry",
    "47": "Construction and extraction", "49": "Installation, maintenance and repair", "51": "Production",
    "53": "Transportation and material moving"}
# Shares are compared only within one publication method: the early task files, the weekly 2025-26 files, and the
# monthly files from June 2026 (which publish only cells above a threshold). Comparisons across methods are not made.
def _method(path):
    if "task_pct_" in path:
        return "early"
    if "aei_raw_" in path:
        return "weekly"
    return "monthly"


MIN_SHARE = 0.1   # percent; groups below this in the earlier period are not ranked (growth from near zero is noise)


def load_events(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def soc_shares(aei):
    """Per Economic Index period: share of classified usage by SOC major group (percent)."""
    tm = aei["task_major"]
    out = []
    for p in aei["periods"]:
        acc, tot = defaultdict(float), 0.0
        for t, v in p["task_pct"].items():
            w = tm.get(t)
            if not w:
                continue   # 'none', 'not_classified' and unmatched tasks
            tot += v
            for g, x in w.items():
                acc[g] += v * x
        if tot:
            out.append({"source": p["source"], "method": _method(p["file"]), "date_start": p["date_start"], "date_end": p["date_end"],
                        "approximate_dates": p.get("approximate_dates", False),
                        "shares": {g: round(100 * v / tot, 3) for g, v in sorted(acc.items())}})
    return sorted(out, key=lambda r: (r["source"], r["date_start"]))


def _growth(a, b):
    g = {}
    for k in SOC_MAJOR:
        x, y = a.get(k, 0), b.get(k, 0)
        if x >= MIN_SHARE and y > 0:
            g[k] = math.log(y / x)
    return g


def targeting(events, shares, source="claude_ai"):
    """For each categorised launch: rank of its group's usage growth over the two latest periods before launch."""
    per = [s for s in shares if s["source"] == source]
    rows = []
    for e in events:
        g = (e.get("soc_major") or "")[:2]
        if not g:
            continue
        d = e["date"]
        prior = [s for s in per if s["date_end"] <= d]
        pairs = [(x, y) for x, y in zip(prior, prior[1:]) if x["method"] == y["method"]]
        if not pairs:
            rows.append({**_ev(e), "testable": False})
            continue
        a, b = pairs[-1]
        gr = _growth(a["shares"], b["shares"])
        ranked = sorted(gr, key=gr.get, reverse=True)
        top = ranked[:max(1, round(len(ranked) / 3))]
        rows.append({**_ev(e), "testable": g in gr, "from": a["date_start"], "to": b["date_start"],
                     "growth_log": round(gr.get(g, float("nan")), 3) if g in gr else None,
                     "rank": ranked.index(g) + 1 if g in ranked else None, "of": len(ranked),
                     "share_pct": b["shares"].get(g), "targeted": g in top})
    return rows


def _ev(e):
    return {"date": e["date"], "provider": e["provider"], "product": e["product"], "category": e["category"],
            "soc_major": e["soc_major"][:2]}


def summarise(rows, first_entry_only=False):
    t = [r for r in rows if r.get("testable")]
    if first_entry_only:
        seen, keep = set(), []
        for r in sorted(t, key=lambda r: r["date"]):
            k = (r["provider"], r["soc_major"])
            if k not in seen:
                seen.add(k); keep.append(r)
        t = keep
    n = len(t)
    hits = sum(r["targeted"] for r in t)
    chance = sum(max(1, round(r["of"] / 3)) / r["of"] for r in t) / n if n else None
    p = sum(math.comb(n, k) * chance ** k * (1 - chance) ** (n - k) for k in range(hits, n + 1)) if n else None
    return {"n": n, "targeted": hits, "share": round(hits / n, 3) if n else None,
            "chance": round(chance, 3) if n else None, "p_one_sided": round(p, 3) if n else None}


def running_share(rows):
    """Cumulative share of testable launches that were targeted, by quarter of launch (percent)."""
    t = sorted((r for r in rows if r.get("testable")), key=lambda r: r["date"])
    out, hits = {}, 0
    for i, r in enumerate(t, 1):
        hits += r["targeted"]
        d = dt.date.fromisoformat(r["date"])
        out[f"{d.year}Q{(d.month - 1) // 3 + 1}"] = round(100 * hits / i, 1)
    return [{"period": k, "value": v} for k, v in out.items()]


def group_series(shares, source="claude_ai"):
    return [{"period": s["date_start"][:7], "approximate": s["approximate_dates"], "method": s["method"],
             **{g: s["shares"].get(g) for g in ("13", "15", "19", "23", "25", "27", "29", "43")}}
            for s in shares if s["source"] == source]


def provider_share(npm, groups, launches=None):
    """Monthly provider share (%) of downloads in each npm group; the current, incomplete month is dropped."""
    this_month = dt.date.today().isoformat()[:7]
    out = {}
    for name, g in groups.items():
        months = sorted({m for p in g["provider"] + g["independent"] for m in npm.get(p, {}) if m < this_month})
        ser = []
        for m in months:
            pv = sum(npm.get(p, {}).get(m, 0) for p in g["provider"])
            iv = sum(npm.get(p, {}).get(m, 0) for p in g["independent"])
            if pv + iv:
                ser.append({"period": m, "value": round(100 * pv / (pv + iv), 1), "provider": pv, "independent": iv})
        out[name] = ser
    return out
