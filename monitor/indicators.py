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

# ------------------------------------------------------------ provisional verdicts
CHART_LABELS = {
    "P1": "Median gross margin, cognitive-work firms minus anchored firms, percentage points by quarter.",
    "P2": "Weekly token volume on OpenRouter, trillions of tokens.",
    "P3": "Cumulative share of launches that fell in the fastest-growing third, percent.",
    "P4": "Direct awards on lock-in grounds, percent of Swedish IT and software awards, by half-year.",
    "P5": "EU IT contract modifications for extra supplies from the original contractor, percent of modifications, by half-year.",
    "P6": "Median gross margin, anchored firms minus cognitive-work firms, percentage points by quarter.",
    "P7": "Median gross margin, compute-layer firms minus application-software firms, percentage points by quarter."}

SUPPORTED, NOT_SUPPORTED, NOT_TESTABLE = "Supported", "Not supported", "Not yet testable"


def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def _gap_change(series, baseline=("2023Q1", "2024Q4"), last=4):
    base = [r["value"] for r in series if baseline[0] <= r["period"] <= baseline[1]]
    recent = [r["value"] for r in series[-last:]]
    if len(base) < 4 or len(recent) < last:
        return None, None, None
    b, r = _mean(base), _mean(recent)
    return round(b, 1), round(r, 1), round(r - b, 1)


def formal_judgment(pid, reading, P, today=None):
    """Formal judgment under the registered rule: made only when the evaluation window has closed."""
    end = (P[pid].get("window") or "/").split("/")[1]
    today = today or dt.date.today().isoformat()
    if not end or today <= end:
        return {"label": "Too early to judge", "window_closes": end}
    lab = reading.get("label")
    return {"label": {"Supported": "Supported", "Not supported": "Contradicted"}.get(lab, "Too early to judge"),
            "window_closes": end}


def verdict(pid, v, P):
    """Screening verdict against the draft minimum effect. Provisional until the protocol is registered."""
    me = P[pid].get("minimum_effect")
    if pid in ("P1", "P6", "P7"):
        b, r, d = _gap_change(v["series"])
        if d is None:
            return {"label": NOT_TESTABLE, "reason": "Too few quarters to compare with the 2023–24 baseline."}
        ok = d <= me if me < 0 else d >= me
        sign = lambda x: f"{x:+.1f}".replace("-", "−")
        return {"label": SUPPORTED if ok else NOT_SUPPORTED, "observed": d, "threshold": me,
                "reason": (f"Gap {sign(b)} pp in 2023–24, {sign(r)} pp in the last four quarters: a change of {sign(d)} pp "
                           f"against a required {sign(me)} pp"
                           + ("." if ok else (", in the predicted direction but too small." if d * me > 0
                                              else ", against the predicted direction."))) }
    if pid == "P2":
        vol = v["series"]
        base = [x["value"] for x in vol if x["period"] < "2025-W27"]
        fold = _mean([x["value"] for x in vol[-4:]]) / _mean(base) if base and len(vol) >= 4 else None
        prices = v.get("series2") or []
        if len(prices) < 2 or prices[0]["period"][:7] == prices[-1]["period"][:7]:
            return {"label": NOT_TESTABLE, "observed": round(fold, 1) if fold else None,
                    "reason": (f"Token volume is {fold:.0f} times its early-2025 level, but the archive of model prices "
                               "began in December 2026, so the fall in prices cannot be checked yet.") if fold else
                              "Volumes or prices are missing."}
        p0, p1 = prices[0]["value"], prices[-1]["value"]
        spend = fold * p1 / p0
        ok = spend >= me and p1 < p0
        return {"label": SUPPORTED if ok else NOT_SUPPORTED, "observed": round(spend, 2), "threshold": me,
                "reason": f"Spending index {spend:.2f} times baseline; prices {'fell' if p1 < p0 else 'did not fall'}."}
    if pid == "P3":
        a = (v.get("targeting") or {}).get("claude_ai", {}).get("all")
        if not a or a["n"] < P[pid].get("minimum_events", 12):
            return {"label": NOT_TESTABLE, "reason": "Fewer launches than the minimum of 12."}
        ok = a["share"] >= me
        return {"label": SUPPORTED if ok else NOT_SUPPORTED, "observed": a["share"], "threshold": me,
                "reason": (f"{a['targeted']} of {a['n']} launches ({100 * a['share']:.0f}%) fell in the fastest-growing third, "
                           f"against {100 * me:.0f}% required and {100 * a['chance']:.0f}% expected by chance.")}
    if pid == "P4":
        dv = v.get("divergence") or {}
        if "low_competence" not in dv:
            return {"label": NOT_TESTABLE, "reason": "Divergence test not yet available."}
        d = dv["low_competence"]["lockin_pct"] - dv["high_competence"]["lockin_pct"]
        ok = d >= 100 * me
        return {"label": SUPPORTED if ok else NOT_SUPPORTED, "observed": round(d, 1), "threshold": 100 * me,
                "reason": (f"Lock-in direct awards: {dv['low_competence']['lockin_pct']}% for buyers with less in-house IT "
                           f"hiring, {dv['high_competence']['lockin_pct']}% for buyers with more, a difference of "
                           f"{d:.1f} points against {100 * me:.0f} required.")}
    if pid == "P5":
        rp = v.get("renewal_prices") or {}
        lo, hi = rp.get("incumbent_low_competence"), rp.get("incumbent_high_competence")
        min_n = v.get("renewal_min_n", 20)
        if not lo or not hi or not lo["median_real_ratio"] or not hi["median_real_ratio"]:
            return {"label": NOT_TESTABLE, "reason": "No renewal pairs yet."}
        d = lo["median_real_ratio"] / hi["median_real_ratio"] - 1
        if min(lo["n"], hi["n"]) < min_n:
            return {"label": NOT_TESTABLE, "observed": round(d, 3), "threshold": me,
                    "reason": (f"When the same supplier wins again, buyers with less in-house IT hiring pay {100 * d:.0f}% more in "
                               f"real terms than buyers with more, in the predicted direction, but there are only {lo['n']} and "
                               f"{hi['n']} renewal pairs (at least {min_n} in each group needed).")}
        ok = d >= me
        return {"label": SUPPORTED if ok else NOT_SUPPORTED, "observed": round(d, 3), "threshold": me,
                "reason": f"Real renewal price difference {100 * d:+.0f}% against {100 * me:.0f}% required."}
    return {"label": NOT_TESTABLE, "reason": ""}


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

    # P3: open-data screening proxies (the decisive test needs provider telemetry, which is closed)
    from . import p3 as P3
    asnap, nsnap = _latest("aei"), _latest("npm_downloads")
    events = P3.load_events(ROOT / "config" / "provider_events.csv")
    shares = P3.soc_shares(asnap["data"]) if asnap else []
    tgt = {src: P3.targeting(events, shares, src) for src in ("claude_ai", "1p_api")} if shares else {}
    npm_groups = P["P3"].get("npm_groups") or {}
    squeeze = P3.provider_share(nsnap["data"], npm_groups) if nsnap else {}
    props["P3"] = {
        "series": P3.running_share(tgt.get("claude_ai", [])),
        "unit": "% of launches",
        "targeting": {src: {"all": P3.summarise(r), "first_entry": P3.summarise(r, True),
                            "launches": [x for x in r if x.get("testable")]} for src, r in tgt.items()},
        "events_total": len(events),
        "events_categorised": sum(1 for e in events if e.get("soc_major")),
        "usage_groups": P3.group_series(shares, "claude_ai"),
        "usage_groups_api": P3.group_series(shares, "1p_api"),
        "group_names": P3.SOC_MAJOR,
        "squeeze": squeeze,
        "test_type": "screening (open data)",
        "data_status": "live" if tgt else "awaiting data",
        "data_note": ("Screening on open data. Usage growth comes from Anthropic's Economic Index, so it shows Claude usage "
                      "only, and is compared only within one publication method. The decisive test needs the providers' "
                      "own telemetry, which is closed."),
        "sources": [_source_note("provider_events", None), _source_note("aei", asnap and asnap["retrieved"]),
                    _source_note("npm_downloads", nsnap and nsnap["retrieved"])]}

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
    # P5: open-data screening proxies (decisive test needs call-off prices from central purchasing bodies)
    from . import p5 as P5
    msnap = _latest("ted_modifications")
    mods = P5.modifications(msnap["data"]) if msnap else []
    ssnap = _latest("eurostat_sppi")
    idx_se = P5.sppi(ssnap, "SE") if ssnap else {}
    idx_eu = P5.sppi(ssnap, "EU27_2020") if ssnap else {}
    renew, sens = {}, []
    if tsnap and idx_se:
        renew = P5.renewal_prices(tsnap["data"], idx_se, comp or None)
        for a, b in [(90, 180), (120, 270), (180, 365)]:
            r = P5.renewal_prices(tsnap["data"], idx_se, None, a, b)
            sens.append({"same_round_days": a, "min_gap_days": b, **r})
    props["P5"] = {
        "series": [{"period": r["period"], "value": r["add_wss_share_pct"]} for r in mods if r["add_wss_share_pct"] is not None],
        "unit": "% of modifications",
        "proxies": mods,
        "proxy_labels": {
            "modifications": "Contract modification notices, IT and software, EU",
            "add_wss_share_pct": "Modifications for additional works, services or supplies from the original contractor, %",
            "sweden_modifications": "Of which Swedish buyers"},
        "renewal_prices": renew,
        "renewal_sensitivity": sens,
        "renewal_min_n": 20,
        "sppi": [{"period": q, "SE": idx_se.get(q), "EU27_2020": idx_eu.get(q)} for q in sorted(set(idx_se) | set(idx_eu))],
        "test_type": "screening (open data)",
        "data_status": "live" if mods else "awaiting data",
        "data_note": ("Screening on open data. Modifications are EU-wide because Swedish buyers publish very few. "
                      "Renewal prices compare successive Swedish awards deflated by the IT services producer price index; "
                      "samples are small. The decisive test needs call-off prices from central purchasing bodies (requested)."),
        "sources": [_source_note("ted_modifications", msnap and msnap["retrieved"]),
                    _source_note("eurostat_sppi", ssnap and ssnap["retrieved"]),
                    _source_note("ted", ted_ret), _source_note("framework_calloffs")]}

    p6 = [{"period": r["period"], "value": -r["value"]} for r in p1]
    props["P6"] = {"series": p6, "unit": "pp", "data_status": "live" if p6 else "awaiting data",
                   "sources": [_source_note("sec_edgar", edgar_ret)]}

    p7 = group_gap(margins, panel7["compute"], panel7["application_software"])
    props["P7"] = {"series": p7, "unit": "pp", "data_status": "live" if p7 else "awaiting data",
                   "sources": [_source_note("sec_edgar", edgar_ret), _source_note("entsoe")]}

    eu, eu_ret = eurostat_series()
    for k, v in props.items():
        v.update({"id": k, "name": P[k]["name"], "indicator": P[k]["indicator"],
                  "threshold_draft": P[k].get("minimum_effect"), "window": P[k].get("window")})
        v["latest"] = v["series"][-1] if v["series"] else None
        v["claim"], v["test"] = P[k].get("claim"), P[k].get("test")
        v["chart_label"] = CHART_LABELS.get(k)
        v["verdict"] = {**verdict(k, v, P), "provisional": not reg}
        v["judgment"] = formal_judgment(k, v["verdict"], P) if reg else {"label": "Not yet registered"}

    status = {"generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "registered": reg, "registration_doi": PREREG.get("registration_doi"),
              "registration_url": PREREG.get("registration_url"), "registration_date": PREREG.get("registration_date"),
              "registration_embargo_until": PREREG.get("registration_embargo_until"),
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
