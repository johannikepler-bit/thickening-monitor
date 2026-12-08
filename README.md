# Thickening Monitor

An open monitor that tests the seven propositions in *Thickening Infrastructures: How AI Shifts and Settles Value in Digital Infrastructures* against public data. The theory and the tests are described in the paper. This repository holds the code, the archived raw data, and the protocol.

## How it works

1. **Connectors** (`monitor/connectors.py`) retrieve each source on a schedule and write dated, compressed snapshots to `data/raw/<source>/`. Snapshots are never overwritten.
2. **Indicators** (`monitor/indicators.py`) compute each proposition's indicator from the snapshots and write `site/data/status.json`.
3. **The site** (`site/`) renders `status.json` and is published with GitHub Pages.
4. **The protocol** (`config/preregistration.yaml`) fixes indicators, thresholds, and evaluation windows. Until it is registered (`registered: true`), the monitor shows indicators but issues no judgments.

Schedules are in `.github/workflows/`: daily (model prices, token volumes, electricity prices), weekly (Epoch AI, SEC EDGAR, TED), and monthly (JobTech, Eurostat).

## Data sources

See `config/sources.yaml` for licenses, attribution lines, and cadence.

| Proposition | Sources | Status |
|---|---|---|
| P1, P6 | SEC EDGAR, Epoch AI | live |
| P2 | OpenRouter model prices (own daily archive), OpenRouter Data API, Eurostat | prices live, volumes need a key |
| P3 | OpenRouter Data API, provider event log | needs a key and the event log |
| P4, P5 | Call-off data from Kammarkollegiet and Adda, TED, Upphandlingsmyndigheten, JobTech | call-off data requested |
| P7 | SEC EDGAR, Epoch AI, ENTSO-E | live, energy prices need a token |

## Secrets

Set these as repository secrets (Settings, Secrets and variables, Actions):

- `OPENROUTER_API_KEY`: any valid OpenRouter key.
- `ENTSOE_TOKEN`: security token from the ENTSO-E Transparency Platform.
- `SEC_USER_AGENT`: a descriptive user agent with a contact address, as the SEC requires, for example `Thickening Monitor research@your-domain`.

## Running locally

```
pip install -r requirements.txt
python -m monitor.fetch daily weekly monthly
python -m monitor.indicators
python -m http.server -d site
```

## License

Code: MIT. Data: each source keeps its own license, listed in `config/sources.yaml`. Derived indicators from OpenRouter's Data API are published under CC BY 4.0 with OpenRouter's attribution line.
