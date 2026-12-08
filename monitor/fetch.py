"""Run connectors from the command line: python -m monitor.fetch <job> ...

Jobs: daily, weekly, monthly, or a single connector name.
"""
import sys
import yaml
from . import connectors as c
from .connectors import ROOT

PREREG = yaml.safe_load((ROOT / "config" / "preregistration.yaml").read_text())


def _npm_packages():
    g = PREREG["propositions"]["P3"].get("npm_groups") or {}
    return sorted({p for v in g.values() for lst in v.values() for p in lst})


def _tickers():
    t = []
    for p in PREREG["propositions"].values():
        for g in (p.get("candidate_pools") or {}).values():
            t += g
    return sorted(set(t))


JOBS = {
    "daily": [c.openrouter_models, c.openrouter_rankings, c.entsoe],
    "weekly": [c.epoch_models, lambda: c.sec_edgar(_tickers()), c.ted, c.ted_modifications],
    "monthly": [c.jobtech_historical, c.jobtech_public_it, c.eurostat_ai, c.eurostat_sppi,
                c.aei_index, lambda: c.npm_downloads(_npm_packages())],
    "backfill": [c.openrouter_backfill],
}


def main(args):
    failed = []
    for a in args:
        args_for = {"sec_edgar": [_tickers()], "npm_downloads": [_npm_packages()]}
        fns = JOBS.get(a) or [lambda a=a: getattr(c, a)(*args_for.get(a, []))]
        for fn in fns:
            try:
                print("ok:", fn())
            except Exception as e:
                failed.append(repr(e))
                print("FAILED:", repr(e))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:] or ["daily"])
