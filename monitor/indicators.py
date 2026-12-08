"""Compute indicators from archived snapshots and write site/data/status.json.

Judgments (supported, contradicted, too early) are issued only after the
pre-registration is in place. Before that, the monitor shows the indicators
and marks every proposition as 'not yet registered'.
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import json
import statistics as st
from collections import defaultdict

import yaml

from .connectors import RAW, ROOT

PREREG = yaml.safe_load((ROOT / "config" / "preregistration.yaml").read_text())
SOURCES = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text())
OUT = ROOT / "site" / "data"


def _snapshots(source):
    return sorted((RAW / source).glob("*.json.gz"))


def _load(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def _latest(source):
    s = _snapshots(source)
    return _load(s[-1]) if s else None


def _source_note(key, retrieved=None, extra=None):
    s = SOURCES[key]
    return {"key": key, "name": s["name"], "license": s.get("license"), "access": s.get("access"),
            "retrieved": retrieved, "attribution": s.get("attribution"), **(extra or {})}


# ------------------------------------------------------------ firm margins
def _quarter(end: str) -> str:
    d = dt.date.fromisoformat(end)
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


REV = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
       "RevenueFromContractWithCustomerIncludingAssessedTax"]
COST = ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfServices", "CostOfGoodsSold"]


def _first(f, keys):
    for k in keys:
        if f.get(k) is not None:
            return k, f[k]
    return None, None


def _rev_gp(f, rev_key=None, cost_key=None):
    """Revenue and gross profit for one period, using fixed concepts when given."""
    rk, rev = (rev_key, f.get(rev_key)) if rev_key else _first(f, REV)
    gp = f.get("GrossProfit")
    if gp is None:
        ck, cost = (cost_key, f.get(cost_key)) if cost_key else _first(f, COST)
        gp = rev - cost if (rev is not None and cost is not None) else None
    return rev, gp


def firm_quarters(v):
    """Quarterly (revenue, gross profit) by calendar quarter, with fourth fiscal quarters
    derived as the annual figure minus the first three quarters of that fiscal year."""
    q = {}
    for end, f in v["quarters"].items():
        rev, gp = _rev_gp(f)
        if rev and gp is not None:
            q[end] = (rev, gp, "reported", f["start"])
    for fy_end, fy in v.get("annual", {}).items():
        if any(abs((dt.date.fromisoformat(e) - dt.date.fromisoformat(fy_end)).days) <= 10 for e in q):
            continue  # fourth quarter already reported
        s0, e0 = dt.date.fromisoformat(fy["start"]), dt.date.fromisoformat(fy_end)
        inside = [e for e, f in v["quarters"].items()
                  if s0 - dt.timedelta(days=10) <= dt.date.fromisoformat(f["start"]) and dt.date.fromisoformat(e) < e0 - dt.timedelta(days=30)]
        if len(inside) != 3:
            continue
        # use the same concepts for the year and its quarters
        rk, _ = _first(fy, REV)
        ck, _ = _first(fy, COST)
        use_gp = fy.get("GrossProfit") is not None and all(v["quarters"][e].get("GrossProfit") is not None for e in inside)
        parts = [v["quarters"][e] for e in inside]
        if rk is None or any(p.get(rk) is None for p in parts):
            continue
        rev4 = fy[rk] - sum(p[rk] for p in parts)
        if use_gp:
            gp4 = fy["GrossProfit"] - sum(p["GrossProfit"] for p in parts)
        elif ck and fy.get(ck) is not None and all(p.get(ck) is not None for p in parts):
            gp4 = (fy[rk] - fy[ck]) - sum(p[rk] - p[ck] for p in parts)
        else:
            continue
        if rev4 > 0:
            q3_end = max(dt.date.fromisoformat(e) for e in inside)
            q[fy_end] = (rev4, gp4, "derived", (q3_end + dt.timedelta(days=1)).isoformat())
    out = {}
    for end, (rev, gp, how, start) in q.items():
        # assign each fiscal quarter to the calendar quarter that contains its midpoint,
        # so that quarters ending a few days into the next calendar quarter are placed correctly
        s0, e0 = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
        mid = s0 + (e0 - s0) / 2
        out[_quarter(mid.isoformat())] = {"margin": 100.0 * gp / rev, "revenue": rev, "how": how,
                                          "fiscal_end": end}
    return out


def _qrange(a, b):
    ya, qa = int(a[:4]), int(a[-1]); yb, qb = int(b[:4]), int(b[-1])
    out = []
    while (ya, qa) <= (yb, qb):
        out.append(f"{ya}Q{qa}")
        ya, qa = (ya + 1, 1) if qa == 4 else (ya, qa + 1)
    return out


def firm_margins():
    snap = _latest("sec_edgar")
    if not snap:
        return {}, {}, None
    detail = {t: firm_quarters(v) for t, v in snap["data"].items() if "error" not in v}
    margins = {t: {q: round(x["margin"], 2) for q, x in d.items()} for t, d in detail.items()}
    return margins, detail, snap["retrieved"]


def balanced_panel(detail, pools):
    """Apply the pre-registered panel rule to each candidate pool."""
    rule = PREREG["panel_rule"]
    need = _qrange(rule["start"], rule["end"])
    manual = rule.get("manual_exclusions") or {}
    panel, report = {}, {}
    for group, firms in pools.items():
        panel[group] = []
        for t in firms:
            d = detail.get(t, {})
            missing = [q for q in need if q not in d]
            if t in manual:
                report[t] = f"excluded: {manual[t]}"
            elif missing:
                report[t] = (f"excluded: no comparable gross margin for {len(missing)} of {len(need)} quarters "
                             f"(first missing {missing[0]})" if len(missing) < len(need) else
                             "excluded: reports no cost of revenue that includes depreciation, so gross margin is not comparable")
            else:
                panel[group].append(t)
                n_der = sum(1 for q in need if d[q]["how"] == "derived")
                report[t] = f"included ({n_der} derived fourth quarters)"
    return panel, report


def group_gap(margins, a, b, since="2022Q1"):
    """Median margin of group a minus median margin of group b, per quarter."""
    qs = sorted({q for t in a + b for q in margins.get(t, {}) if q >= since})
    out = []
    for q in qs:
        va = [margins[t][q] for t in a if q in margins.get(t, {})]
        vb = [margins[t][q] for t in b if q in margins.get(t, {})]
        # balanced panel: report a quarter only when every firm in both groups has reported it
        if a and b and len(va) == len(a) and len(vb) == len(b):
            out.append({"period": q, "value": round(st.median(va) - st.median(vb), 2),
                        "n_a": len(va), "n_b": len(vb)})
    return out


# ------------------------------------------------------------ model prices
def price_index():
    """Median price per million completion tokens across paid models, one point per snapshot."""
    pts = []
    for p in _snapshots("openrouter_models"):
        snap = _load(p)
        prices = []
        for m in snap["data"]:
            try:
                c = float(m.get("completion") or 0)
            except ValueError:
                continue
            if c > 0:
                prices.append(c * 1e6)
        if prices:
            pts.append({"period": p.name[:10], "value": round(st.median(prices), 3), "n_models": len(prices)})
    return pts


def token_volume():
    """Weekly total tokens across the top 50 models plus the long tail (OpenRouter, CC BY 4.0)."""
    cells = {}   # (date, model) -> tokens; later snapshots overwrite earlier ones
    meta = None
    for p in _snapshots("openrouter_rankings"):
        snap = _load(p)
        meta = snap["meta"]
        for r in snap["data"]:
            cells[(r["date"], r["model_permaslug"])] = int(r["total_tokens"])
    days = defaultdict(int)
    for (d, _), v in cells.items():
        days[d] += v
    weeks = defaultdict(int)
    last = max(days) if days else None
    for d, v in days.items():
        if last and dt.date.fromisoformat(d).isocalendar()[:2] == dt.date.fromisoformat(last).isocalendar()[:2]:
            continue  # skip the incomplete current week
        y, w, _ = dt.date.fromisoformat(d).isocalendar()
        weeks[f"{y}-W{w:02d}"] += v
    return [{"period": k, "value": v / 1e12} for k, v in sorted(weeks.items())], meta


# ------------------------------------------------------------ procurement and labor
def ted_counts():
    snap = _latest("ted")
    if not snap:
        return [], None
    per_year = defaultdict(lambda: {"notices": 0, "framework": 0})
    for n in snap["data"]:
        y = (n.get("publication-date") or "")[:4]
        if not y:
            continue
        per_year[y]["notices"] += 1
        fa = n.get("framework-agreement-lot")
        if fa and any(str(x).lower() not in ("none", "fa-wo-rcomp-none") for x in (fa if isinstance(fa, list) else [fa])):
            per_year[y]["framework"] += 1
    return [{"period": y, **v} for y, v in sorted(per_year.items())], snap["retrieved"]


def jobtech_series():
    snap = _latest("jobtech_historical")
    if not snap:
        return {}, None
    out = defaultdict(list)
    for r in snap["data"]:
        if r["count"] is not None:
            out[r["series"]].append({"period": r["month"], "value": r["count"]})
    return dict(out), snap["retrieved"]


def eurostat_series():
    snap = _latest("eurostat_ai")
    if not snap:
        return [], None
    j = snap["data"]
    ids, size, dims = j["id"], j["size"], j["dimension"]
    idx = {d: dims[d]["category"]["index"] for d in ids}

    def value(**sel):
        pos = 0
        for d, n in zip(ids, size):
            pos = pos * n + idx[d][sel[d]]
        return j["value"].get(str(pos))

    rows = []
    for t in idx["time"]:
        for g in idx["geo"]:
            try:
                v = value(freq="A", size_emp="GE10", nace_r2=list(idx["nace_r2"])[0],
                          indic_is="E_AI_TANY", unit="PC_ENT", geo=g, time=t)
            except KeyError:
                v = None
            if v is not None:
                rows.append({"period": t, "geo": g, "value": v})
    return rows, snap["retrieved"]


# ------------------------------------------------------------ assemble
def build():
    margins, detail, edgar_ret = firm_margins()
    P = PREREG["propositions"]
    panel1, rep1 = balanced_panel(detail, P["P1"]["candidate_pools"])
    panel7, rep7 = balanced_panel(detail, P["P7"]["candidate_pools"])
    reg = PREREG["registered"]
    judgment = None if reg else "not yet registered"
    props = {}

    p1 = group_gap(margins, panel1["cognitive_work"], panel1["anchored"])
    props["P1"] = {"series": p1, "unit": "pp", "data_status": "live" if p1 else "awaiting data",
                   "sources": [_source_note("sec_edgar", edgar_ret)]}

    prices = price_index()
    vol, vmeta = token_volume()
    props["P2"] = {"series": vol, "unit": "trillion tokens per week", "series2": prices,
                   "series2_label": "median completion price, USD per million tokens",
                   "data_status": "live" if vol else ("partial: prices archived daily, volumes need an OpenRouter key" if prices else "awaiting data"),
                   "sources": [_source_note("openrouter_models", prices[-1]["period"] if prices else None),
                               _source_note("openrouter_rankings", vmeta and vmeta.get("as_of"))]}

    props["P3"] = {"series": [], "data_status": "awaiting provider event log and OpenRouter key",
                   "sources": [_source_note("openrouter_rankings")]}

    ted, ted_ret = ted_counts()
    jt, jt_ret = jobtech_series()
    # P4: open-data screening proxies (decisive tests need the requested call-off data)
    from . import p4 as P4
    tsnap = _latest("ted")
    aw = P4.incumbent_flags(P4.awards(tsnap["data"])) if tsnap else []
    p4rows = P4.series(aw)
    jsnap = _latest("jobtech_public_it")
    comp = P4.competence(jsnap["data"]) if jsnap else {}
    props["P4"] = {
        "series": [{"period": r["period"], "value": r["lockin_share_pct"]} for r in p4rows if r["lockin_share_pct"] is not None],
        "unit": "% of awards",
        "proxies": p4rows,
        "proxy_labels": {
            "lockin_share_pct": "Direct awards justified by technical reasons or exclusive rights, % of IT and software awards",
            "single_bid_share_pct": "Lots with a single bid, %",
            "median_bids": "Median number of bids per lot",
            "incumbent_rewin_pct": "Awards won again by the previous winner (same buyer and CPV group), %"},
        "public_it_ads": P4.public_it_ads(jsnap["data"]) if jsnap else [],
        "divergence": P4.divergence(aw, comp) if comp else {"note": "public IT job ads not yet retrieved"},
        "test_type": "screening (open data)",
        "context": {"ted_notices_it_software_sweden": ted, "jobtech": jt},
        "data_status": "live" if p4rows else "awaiting data",
        "data_note": "Screening on open data. The decisive test needs call-off data from central purchasing bodies (requested).",
        "sources": [_source_note("ted", ted_ret), _source_note("jobtech_public_it", jsnap and jsnap["retrieved"]),
                    _source_note("framework_calloffs")]}
    props["P5"] = {"series": [], "data_status": "awaiting call-off data from central purchasing bodies (requested)",
                   "sources": [_source_note("framework_calloffs"), _source_note("ted", ted_ret)]}

    p6 = [{"period": r["period"], "value": -r["value"]} for r in p1]
    props["P6"] = {"series": p6, "unit": "pp", "data_status": "live" if p6 else "awaiting data",
                   "sources": [_source_note("sec_edgar", edgar_ret)]}

    p7 = group_gap(margins, panel7["compute"], panel7["application_software"])
    props["P7"] = {"series": p7, "unit": "pp", "data_status": "live" if p7 else "awaiting data",
                   "sources": [_source_note("sec_edgar", edgar_ret), _source_note("entsoe")]}

    eu, eu_ret = eurostat_series()
    for k, v in props.items():
        v.update({"id": k, "name": P[k]["name"], "indicator": P[k]["indicator"], "judgment": judgment,
                  "threshold_draft": P[k].get("minimum_effect"), "window": P[k].get("window")})
        v["latest"] = v["series"][-1] if v["series"] else None

    status = {"generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "registered": reg, "registration_doi": PREREG.get("registration_doi"),
              "judgment_rule": PREREG["judgment_rule"], "propositions": props,
              "context": {"eurostat_ai_use": {"series": eu, "source": _source_note("eurostat_ai", eu_ret)}},
              "firm_margins": margins,
              "panels": {"P1": panel1, "P7": panel7, "selection": {**rep1, **rep7},
                         "rule": PREREG["panel_rule"]["description"]}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "status.json").write_text(json.dumps(status, ensure_ascii=False, indent=1))
    return status


if __name__ == "__main__":
    s = build()
    for k, v in s["propositions"].items():
        print(k, v["data_status"], v["latest"])
