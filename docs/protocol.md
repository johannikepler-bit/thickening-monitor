# Protocol (draft for the online supplement)

Status: draft, not registered. Values marked DRAFT in `config/preregistration.yaml` are proposals for the authors to confirm.

## 1. Judgment rule
A proposition is supported when the predicted difference appears in the predicted direction, exceeds the minimum effect, and holds within the evaluation window after the listed controls. It is contradicted when the window has closed with enough observations to detect the minimum effect and the difference is absent or reversed. Otherwise it is too early to judge. No judgment is issued before registration.

## 2. Indicators by proposition
See `config/preregistration.yaml`. For each proposition the file lists the indicator, sources, comparison groups, baseline, evaluation window, minimum effect, and expected direction.

## 3. Construction of indicators
- **Gross margins (P1, P6, P7).** Quarterly revenue and cost of revenue from SEC EDGAR XBRL company facts. Gross margin is gross profit divided by revenue, or revenue minus cost of revenue divided by revenue when gross profit is not reported. Fiscal quarters are assigned to the calendar quarter in which they end. Group values are medians across firms, computed only when at least three firms per group report in the quarter. Firms without cost of revenue are excluded from margin indicators.
- **Model prices (P2).** Daily snapshot of the OpenRouter model list. The price index is the median completion price per million tokens across paid models.
- **Token volumes (P2, P3).** OpenRouter Data API, rankings-daily, summed per ISO week across the top 50 models and the long tail.
- **P4 screening proxies (open data).** From TED contract award notices (eForms, 2024 onward) for Swedish buyers in CPV divisions 72 and 48, per half-year:
  1. share of awards made directly, without competition, with the justification that only one supplier can deliver for technical reasons or exclusive rights, or that the award concerns additional or repeated services from the original supplier (BT-136);
  2. share of lots that received a single bid, and the median number of bids (BT-759);
  3. share of awards won again by a winner of the same buyer's previous award in the same CPV group (matched on organization numbers).
  In-house competence is the number of Data/IT job ads from the buyer's organization number in JobTech historical ads, 2023 to 2024. The divergence test compares buyers above and below the median of job ads per award. All P4 proxies are screening evidence: they show whether the predicted pattern appears, but call-offs from framework agreements are missing and size is only partly controlled.
- **Procurement context (P4, P5).** TED notices from Swedish buyers with CPV divisions 72 and 48 since January 1, 2023. Call-offs from framework agreements are added when the requested data arrive.
- **Hiring context (P4).** Monthly counts of Data/IT job ads and of ads mentioning AI in JobTech historical ads.

## 4. Known limitations
- Medians over changing firm sets can move because firms enter or leave the sample. Before registration, decide whether to use a balanced panel.
- Fourth fiscal quarters are often reported only in annual filings, which leaves gaps in the quarterly series. Derivation from annual totals is planned.
- Token counts come from each provider's tokenizer and are not strictly comparable across providers.

## 5. Change log
See `docs/changelog.md`.
