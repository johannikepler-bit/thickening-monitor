"""Connectors for the Thickening Monitor.

Each connector retrieves one source, keeps the fields the indicators need,
and writes a dated snapshot to data/raw/<source>/. Snapshots are never
overwritten, so every published value can be traced to the file it came from.
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import pathlib
import time
import xml.etree.ElementTree as ET

import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
TODAY = dt.date.today().isoformat()
UA = os.environ.get("SEC_USER_AGENT", "ThickeningMonitor/0.1 (research prototype)")


def _get(url, **kw):
    headers = kw.pop("headers", {})
    headers.setdefault("User-Agent", UA)
    for attempt in range(4):
        r = requests.get(url, headers=headers, timeout=60, **kw)
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(5 * (attempt + 1))
            continue
        r.raise_for_status()
        return r
    r.raise_for_status()
    return r


def _write(source: str, payload, name: str | None = None, meta: dict | None = None) -> pathlib.Path:
    d = RAW / source
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{name or TODAY}.json.gz"
    record = {"source": source, "retrieved": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "meta": meta or {}, "data": payload}
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, sort_keys=True)
    return path


# ---------------------------------------------------------------- OpenRouter
def openrouter_models():
    """Daily snapshot of model prices. No open source keeps this history, so we keep it."""
    full = _get("https://openrouter.ai/api/v1/models").content
    models = json.loads(full)["data"]
    keep = []
    for m in models:
        p = m.get("pricing") or {}
        keep.append({
            "id": m.get("id"), "canonical_slug": m.get("canonical_slug"), "created": m.get("created"),
            "context_length": m.get("context_length"),
            "prompt": p.get("prompt"), "completion": p.get("completion"),
            "request": p.get("request"), "input_cache_read": p.get("input_cache_read"),
        })
    return _write("openrouter_models", keep, meta={"n_models": len(keep),
                                                   "sha256_full_response": hashlib.sha256(full).hexdigest()})


def openrouter_rankings(start: str | None = None, end: str | None = None):
    """Daily token volumes for the top 50 models (CC BY 4.0). Needs OPENROUTER_API_KEY."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        print("openrouter_rankings: OPENROUTER_API_KEY not set, skipped")
        return None
    params = {k: v for k, v in {"start_date": start, "end_date": end}.items() if v}
    r = _get("https://openrouter.ai/api/v1/datasets/rankings-daily",
             headers={"Authorization": f"Bearer {key}"}, params=params).json()
    name = f"{r['meta']['start_date']}_{r['meta']['end_date']}"
    return _write("openrouter_rankings", r["data"], name=name, meta=r["meta"])


def openrouter_backfill():
    """Backfill rankings from 2025-01-01 in windows of at most 366 days."""
    start = dt.date(2025, 1, 1)
    end = dt.date.today() - dt.timedelta(days=1)
    out = []
    while start <= end:
        stop = min(start + dt.timedelta(days=365), end)
        out.append(openrouter_rankings(start.isoformat(), stop.isoformat()))
        start = stop + dt.timedelta(days=1)
    return out


# ---------------------------------------------------------------- Epoch AI
def epoch_models():
    """Weekly copy of Epoch AI's model database, stored only when it has changed."""
    content = _get("https://epoch.ai/data/all_ai_models.csv").content
    digest = hashlib.sha256(content).hexdigest()
    d = RAW / "epoch_models"
    d.mkdir(parents=True, exist_ok=True)
    last = sorted(d.glob("*.sha256"))
    if last and last[-1].read_text().strip() == digest:
        print("epoch_models: unchanged")
        return None
    (d / f"{TODAY}.csv.gz").write_bytes(gzip.compress(content))
    (d / f"{TODAY}.sha256").write_text(digest)
    return d / f"{TODAY}.csv.gz"


# ---------------------------------------------------------------- SEC EDGAR
_TICKERS = None
CONCEPTS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
            "CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfServices", "CostOfGoodsSold", "GrossProfit"]


# CIKs verified against data.sec.gov/submissions on 2026-12-08
CIKS = {"NVDA": 1045810, "AMD": 2488, "CRM": 1108524, "ADBE": 796343, "INTU": 896878, "NOW": 1373715,
        "AVGO": 1730168, "MU": 723125, "ACN": 1467373, "CTSH": 1058290, "EPAM": 1352010, "IT": 749251,
        "MCO": 1059556, "SPGI": 64040, "VEEV": 1393052, "VRSK": 1442145, "FICO": 814547, "CHGG": 1364954,
        "UPWK": 1627475, "DUOL": 1562088, "CNXC": 1803599, "TASK": 1829864,
        "EXLS": 1297989, "G": 1398659, "TTEC": 1013880, "FORR": 1023313, "COUR": 1651562, "LZ": 1286139,
        "SSTK": 1549346, "EFX": 33185, "TRU": 1552033, "MSCI": 1408198, "BR": 1383312, "MORN": 1289419,
        "MRVL": 1835632, "ANET": 1596532, "VRT": 1674101, "SMCI": 1375365, "EQIX": 1101239, "DLR": 1297996,
        "WDAY": 1327811, "ADSK": 769397, "HUBS": 1404655, "TEAM": 1650372, "DOCU": 1261333}


def _cik(ticker: str) -> str:
    global _TICKERS
    if ticker.upper() in CIKS:
        return str(CIKS[ticker.upper()]).zfill(10)
    hits = _get("https://efts.sec.gov/LATEST/search-index", params={"keysTyped": ticker}).json()["hits"]["hits"]
    for h in hits:
        if ticker.upper() in [x.strip().upper() for x in (h["_source"].get("tickers") or "").split(",")]:
            CIKS[ticker.upper()] = int(h["_id"])
            return h["_id"].zfill(10)
    if _TICKERS is None:
        j = _get("https://www.sec.gov/files/company_tickers.json").json()
        _TICKERS = {v["ticker"].upper(): str(v["cik_str"]).zfill(10) for v in j.values()}
    return _TICKERS[ticker.upper()]


def sec_edgar(tickers):
    """Quarterly revenue, cost of revenue and gross profit for the firm groups.

    The SEC refuses requests without a contact address in the User-Agent, so the
    connector stops if SEC_USER_AGENT is not set. A run in which more than a fifth
    of the firms fail is not saved, so a failed run never replaces good data."""
    if "@" not in os.environ.get("SEC_USER_AGENT", ""):
        raise RuntimeError("sec_edgar: set the SEC_USER_AGENT secret to a name and contact address, "
                           "for example 'Thickening Monitor research@example.org'")
    out = {}
    for t in tickers:
        try:
            cik = _cik(t)
            facts = _get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").json()
        except Exception as e:  # keep going, record the failure
            out[t] = {"error": str(e)}
            continue
        gaap = facts.get("facts", {}).get("us-gaap", {})
        rows, annual = {}, {}
        for c in CONCEPTS:
            # keep the most recently filed value for each period, so restatements win
            for u in sorted(gaap.get(c, {}).get("units", {}).get("USD", []), key=lambda u: u.get("filed", "")):
                if "start" not in u:
                    continue
                days = (dt.date.fromisoformat(u["end"]) - dt.date.fromisoformat(u["start"])).days
                if 80 <= days <= 100:
                    rows.setdefault(u["end"], {"start": u["start"]})[c] = u["val"]
                elif 350 <= days <= 380:
                    annual.setdefault(u["end"], {"start": u["start"]})[c] = u["val"]
        out[t] = {"cik": cik, "name": facts.get("entityName"), "quarters": rows, "annual": annual}
        time.sleep(0.2)  # SEC asks for at most 10 requests per second
    failed = [t for t, v in out.items() if "error" in v]
    if len(failed) > 0.2 * len(tickers):
        raise RuntimeError(f"sec_edgar: {len(failed)} of {len(tickers)} firms failed, snapshot not saved. "
                           f"First error: {out[failed[0]]['error']}")
    return _write("sec_edgar", out, meta={"tickers": tickers, "failed": failed})


# ---------------------------------------------------------------- TED
TED_QUERY = "buyer-country=SWE AND classification-cpv IN (72000000 48000000) AND publication-date>={since}"
TED_FIELDS = ["publication-number", "publication-date", "notice-type", "procedure-type", "buyer-name",
              "organisation-identifier-buyer", "classification-cpv",
              "framework-agreement-lot", "winner-name", "winner-identifier", "total-value", "result-value-lot",
              "BT-759-LotResult",          # number of tenders received, per lot result
              "BT-136-Procedure",          # justification for direct award without prior publication
              "BT-200-Contract",           # reason for contract modification
              "renewal-maximum-lot", "duration-period-value-lot", "duration-period-unit-lot"]


def ted(since: str = "20230101"):
    """Swedish notices for IT services and software since a date."""
    url = "https://api.ted.europa.eu/v3/notices/search"
    body = {"query": TED_QUERY.format(since=since), "fields": TED_FIELDS, "limit": 250,
            "paginationMode": "ITERATION", "scope": "ALL"}
    notices, token = [], None
    for _ in range(400):
        if token:
            body["iterationNextToken"] = token
        r = requests.post(url, json=body, timeout=120, headers={"User-Agent": UA})
        if r.status_code == 400:   # field list changed upstream: fall back to the minimum
            body["fields"] = ["publication-number", "publication-date", "notice-type", "buyer-name"]
            r = requests.post(url, json=body, timeout=120, headers={"User-Agent": UA})
        r.raise_for_status()
        j = r.json()
        for n in j.get("notices", []):
            n.pop("links", None)
            notices.append(n)
        token = j.get("iterationNextToken")
        if not token or not j.get("notices") or len(notices) >= j.get("totalNoticeCount", 10**9):
            break
    return _write("ted", notices, meta={"query": body["query"], "fields": body["fields"], "n": len(notices)})


# ---------------------------------------------------------------- JobTech
JOBTECH_FIELD_IT = "apaJ_2ja_LuF"   # occupation field: Data/IT


def jobtech_historical(start_year: int = 2023):
    """Monthly counts of Data/IT job ads, and of ads that mention AI, in Sweden."""
    rows = []
    today = dt.date.today()
    y, m = start_year, 1
    while (y, m) <= (today.year, today.month):
        a = dt.date(y, m, 1)
        b = dt.date(y + (m == 12), (m % 12) + 1, 1)
        for label, params in {"it_ads": {"occupation-field": JOBTECH_FIELD_IT},
                              "ai_ads": {"q": "AI"}}.items():
            p = {"published-after": f"{a}T00:00:00", "published-before": f"{b}T00:00:00", "limit": 0, **params}
            try:
                n = _get("https://historical.api.jobtechdev.se/search", params=p).json()["total"]["value"]
            except Exception as e:
                n = None
            rows.append({"month": a.isoformat()[:7], "series": label, "count": n})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return _write("jobtech_historical", rows, name=TODAY)


# ---------------------------------------------------------------- Eurostat
def eurostat_ai():
    j = _get("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/isoc_eb_ai",
             params={"format": "JSON", "lang": "EN", "geo": ["SE", "EU27_2020"]}).json()
    return _write("eurostat_ai", j, meta={"dataset": "isoc_eb_ai"})


# ---------------------------------------------------------------- ENTSO-E
ZONES = {"SE1": "10Y1001A1001A44P", "SE2": "10Y1001A1001A45N", "SE3": "10Y1001A1001A46L", "SE4": "10Y1001A1001A47J"}


def entsoe(days: int = 7):
    """Day-ahead prices for the Swedish bidding zones (A44). Needs ENTSOE_TOKEN."""
    token = os.environ.get("ENTSOE_TOKEN")
    if not token:
        print("entsoe: ENTSOE_TOKEN not set, skipped")
        return None
    end = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - dt.timedelta(days=days)
    out = {}
    for zone, eic in ZONES.items():
        r = _get("https://web-api.tp.entsoe.eu/api", params={
            "securityToken": token, "documentType": "A44", "in_Domain": eic, "out_Domain": eic,
            "periodStart": start.strftime("%Y%m%d%H%M"), "periodEnd": end.strftime("%Y%m%d%H%M")})
        root = ET.fromstring(r.content)
        ns = {"n": root.tag.split("}")[0].strip("{")}
        prices = [float(p.find("n:price.amount", ns).text) for p in root.iterfind(".//n:Point", ns)]
        out[zone] = {"mean": sum(prices) / len(prices) if prices else None, "n": len(prices)}
    return _write("entsoe", out, meta={"start": start.isoformat(), "end": end.isoformat()})


def jobtech_public_it(start_year: int = 2023):
    """Monthly Data/IT job ads from public employers, counted per organization number.

    Swedish public bodies have organization numbers that start with 2 (state agencies 202100,
    municipalities 212000, regions 232100). The counts proxy in-house IT competence (P4)."""
    out = []
    today = dt.date.today()
    y, m = start_year, 1
    while (y, m) <= (today.year, today.month):
        a = dt.date(y, m, 1)
        b = dt.date(y + (m == 12), (m % 12) + 1, 1)
        counts, offset = {}, 0
        while True:
            p = {"occupation-field": JOBTECH_FIELD_IT, "employer": "2", "published-after": f"{a}T00:00:00",
                 "published-before": f"{b}T00:00:00", "limit": 100, "offset": offset}
            j = _get("https://historical.api.jobtechdev.se/search", params=p).json()
            for h in j.get("hits", []):
                org = (h.get("employer") or {}).get("organization_number")
                if org:
                    counts[org] = counts.get(org, 0) + max(1, h.get("number_of_vacancies") or 1)
            offset += 100
            if offset >= j["total"]["value"] or not j.get("hits") or offset >= 2000:
                break
        out.append({"month": a.isoformat()[:7], "ads_by_org": counts, "total_ads": j["total"]["value"]})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return _write("jobtech_public_it", out)


TED_MOD_FIELDS = ["publication-number", "publication-date", "buyer-country", "notice-type", "classification-cpv",
                  "BT-200-Contract", "modification-previous-notice-identifier", "total-value", "result-value-notice"]


def ted_modifications(since: str = "20240101"):
    """EU-wide contract modification notices for IT services and software (eForms, from 2024)."""
    url = "https://api.ted.europa.eu/v3/notices/search"
    body = {"query": f"notice-type=can-modif AND classification-cpv IN (72000000 48000000) AND publication-date>={since}",
            "fields": TED_MOD_FIELDS, "limit": 250, "paginationMode": "ITERATION", "scope": "ALL"}
    notices, token = [], None
    for _ in range(400):
        if token:
            body["iterationNextToken"] = token
        r = requests.post(url, json=body, timeout=120, headers={"User-Agent": UA})
        r.raise_for_status()
        j = r.json()
        for n in j.get("notices", []):
            n.pop("links", None)
            notices.append(n)
        token = j.get("iterationNextToken")
        if not token or not j.get("notices") or len(notices) >= j.get("totalNoticeCount", 10**9):
            break
    return _write("ted_modifications", notices, meta={"query": body["query"], "n": len(notices)})


def eurostat_sppi():
    """Services producer price index for computer programming and consultancy (NACE J62), quarterly."""
    j = _get("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/sts_sepp_q",
             params={"format": "JSON", "lang": "EN", "nace_r2": "J62", "geo": ["SE", "EU27_2020"],
                     "unit": "I21", "indic_bt": "PRC_PRR", "s_adj": "NSA"}).json()
    return _write("eurostat_sppi", j, meta={"dataset": "sts_sepp_q", "nace_r2": "J62"})


# ---------------------------------------------------------------- Anthropic Economic Index (P3)
AEI_BASE = "https://huggingface.co/datasets/Anthropic/EconomicIndex"
AEI_ONET = "release_2025_09_15/data/intermediate/onet_task_statements.csv"
# Early releases publish task shares without dates in the file; periods from the release reports (approximate).
AEI_EARLY = {"release_2025_03_27/task_pct_v1.csv": ("2024-12-01", "2025-02-01"),
             "release_2025_03_27/task_pct_v2.csv": ("2025-02-24", "2025-03-08")}


def _aei_rows(path):
    """Stream one AEI file and yield (date_start, date_end, task_text_or_id, kind, pct) for global task shares."""
    r = requests.get(f"{AEI_BASE}/resolve/main/{path}", headers={"User-Agent": UA}, stream=True, timeout=300)
    r.raise_for_status()
    lines = (l.decode("utf-8") for l in r.iter_lines() if l)
    for row in csv.DictReader(lines):
        if "facet" in row:   # 2025-09 to 2026-03 schema
            if row["geo_id"] == "GLOBAL" and row["facet"] == "onet_task" and row["variable"] == "onet_task_pct":
                yield row["date_start"], row["date_end"], row["cluster_name"].lower(), "text", float(row["value"])
        elif "category_name" in row:   # 2026-06 schema
            if row["geo_id"] == "GLOBAL" and row["category_name"] == "onet" and row["hierarchy_level"] == "0" \
                    and row["metric_id"] == "pct":
                yield row["date_start"], row["date_end"], row["node_external_id"], "id", float(row["value"])


def aei_index():
    """Task shares of Claude usage (claude.ai and first-party API) per published period, plus a task-to-SOC map.

    Releases already parsed in the previous snapshot are reused, so each large file is read once."""
    prev = {}
    snaps = sorted((RAW / "aei").glob("*.json.gz")) if (RAW / "aei").exists() else []
    if snaps:
        with gzip.open(snaps[-1], "rt", encoding="utf-8") as f:
            old = json.load(f)["data"]
        prev = {}
        for p in old["periods"]:   # a file can hold several months, so keep every period per file
            prev.setdefault(p["file"], []).append(p)
        task_major, id_text = old["task_major"], old["id_text"]
    else:
        task_major, id_text = {}, {}
    if not task_major:
        txt = _get(f"{AEI_BASE}/resolve/main/{AEI_ONET}").text
        occ = {}
        for row in csv.DictReader(io.StringIO(txt)):
            t = row["Task"].strip().lower()
            id_text[row["Task ID"]] = t
            occ.setdefault(t, []).append(row["O*NET-SOC Code"][:2])
        for t, groups in occ.items():   # split a task shared by several occupations evenly across them
            w = {}
            for g in groups:
                w[g] = w.get(g, 0) + 1 / len(groups)
            task_major[t] = {g: round(v, 4) for g, v in w.items()}
    tree = _get(f"https://huggingface.co/api/datasets/Anthropic/EconomicIndex/tree/main?recursive=true").json()
    files = [f["path"] for f in tree if f["type"] == "file" and f["path"].endswith(".csv")
             and ("aei_raw_" in f["path"] or "/aei_1p_api_" in f["path"] or "/aei_claude_ai_" in f["path"])]
    periods = []
    for path, (s, e) in AEI_EARLY.items():
        if path in prev:
            periods.extend(prev[path]); continue
        txt = _get(f"{AEI_BASE}/resolve/main/{path}").text
        shares = {r["task_name"].lower(): float(r["pct"]) for r in csv.DictReader(io.StringIO(txt))}
        periods.append({"file": path, "source": "claude_ai", "date_start": s, "date_end": e,
                        "approximate_dates": True, "task_pct": shares})
    for path in sorted(files):
        if path in prev:
            periods.extend(prev[path]); continue
        source = "1p_api" if "1p_api" in path else "claude_ai"
        by = {}
        for s, e, key, kind, v in _aei_rows(path):
            t = key if kind == "text" else id_text.get(key)
            if t:
                d = by.setdefault((s, e), {})
                d[t] = d.get(t, 0) + v
        for (s, e), shares in sorted(by.items()):
            periods.append({"file": path, "source": source, "date_start": s, "date_end": e,
                            "approximate_dates": False, "task_pct": {k: round(v, 5) for k, v in shares.items()}})
    # a file may hold several months: keep one entry per (file, month)
    seen, out = set(), []
    for p in periods:
        k = (p["file"], p["date_start"])
        if k not in seen:
            seen.add(k); out.append(p)
    return _write("aei", {"periods": out, "task_major": task_major, "id_text": id_text},
                  meta={"files": len(out)})


# ---------------------------------------------------------------- npm downloads (P3)
def npm_downloads(packages, start: str = "2024-01-01"):
    """Monthly downloads per npm package (registry API, at most 18 months per request)."""
    end = dt.date.today() - dt.timedelta(days=1)
    out = {}
    for p in packages:
        monthly = {}
        s = dt.date.fromisoformat(start)
        while s <= end:
            e = min(s + dt.timedelta(days=500), end)
            r = requests.get(f"https://api.npmjs.org/downloads/range/{s}:{e}/{p.replace('/', '%2F')}",
                             headers={"User-Agent": UA}, timeout=60)
            if r.status_code == 404:
                break
            r.raise_for_status()
            for d in r.json().get("downloads", []):
                m = d["day"][:7]
                monthly[m] = monthly.get(m, 0) + d["downloads"]
            s = e + dt.timedelta(days=1)
            time.sleep(0.5)
        out[p] = monthly
    return _write("npm_downloads", out, meta={"packages": len(out), "complete_through": end.isoformat()})
