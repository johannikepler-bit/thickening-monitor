# Protocol (online supplement)

Status: adopted for registration on December 8, 2026. The registration DOI is recorded in `config/preregistration.yaml` once OSF has issued it.

## 1. Judgment rule
A proposition is supported when the predicted difference appears in the predicted direction, exceeds the minimum effect, and holds within the evaluation window after the listed controls. It is contradicted when the window has closed with enough observations to detect the minimum effect and the difference is absent or reversed. Otherwise it is too early to judge.

Before registration, and between registration and the close of each evaluation window, the monitor shows a reading. The reading applies the minimum effect to the data collected so far and is labelled supported, not supported, or not yet testable (when a required series or sample is missing). A formal judgment is made when the evaluation window closes: a reading of supported becomes supported, a reading of not supported becomes contradicted, and a proposition that is not yet testable remains too early to judge. Readings for P3, P4, and P5 rest on screening proxies from open data and are labelled as such.

### Prior knowledge of the data
The authors built the monitor and published screening readings for all seven propositions on December 8, 2026, before registration. The thresholds and windows were set when the monitor was built and were adopted unchanged. The readings at registration are archived with it (`status-at-registration.json`).

## 2. Indicators by proposition
See `config/preregistration.yaml`. For each proposition the file lists the indicator, sources, comparison groups, baseline, evaluation window, minimum effect, and expected direction.

## 3. Construction of indicators
- **Gross margins (P1, P6, P7).** Quarterly revenue and cost of revenue from SEC EDGAR XBRL company facts. Gross margin is gross profit divided by revenue, or revenue minus cost of revenue divided by revenue when gross profit is not reported. Fourth fiscal quarters are derived as the annual figure minus the first three quarters. Fiscal quarters are assigned to the calendar quarter that contains their midpoint. Firms enter the frozen panels by the rule in `docs/panel.md`, and every firm in a group must report for a quarter to be computed. The reading compares the mean gap over the last four quarters with the mean gap over 2023 to 2024. P6 uses the P1 comparison read from the protected side.
- **Model prices (P2).** Daily snapshot of the OpenRouter model list. The price index is the median completion price per million tokens across paid models.
- **Token volumes (P2, P3).** OpenRouter Data API, rankings-daily, summed per ISO week across the top 50 models and the long tail.
- **P3 screening proxies (open data).**
  1. Launch log: `config/provider_events.csv` lists first-party launches by model providers (Anthropic, OpenAI, Google, Mistral) from January 2025, each with its date, public source and an occupational category (SOC major group). General-purpose agents and browsers are logged but not categorised. One coder; the log is open for correction.
  2. Targeting: occupational shares of Claude usage come from the Anthropic Economic Index (claude.ai and first-party API). Task shares are mapped to SOC major groups through O*NET task statements; a task shared by several occupations is split evenly. For each categorised launch, growth (log ratio of shares) is computed over the two latest Index periods that end before the launch and use the same publication method (early task files, weekly 2025–26 files, monthly files from June 2026). A launch is targeted if its group is in the top third by growth; groups below 0.1% of usage are not ranked. The proxy is the share of launches targeted, against the share expected by chance, with a one-sided binomial test. Variants: first entry per provider and group, and API usage.
  3. Squeeze: provider share of monthly npm downloads in two developer-tool categories (coding agents; agent frameworks and SDKs), with package lists in `config/preregistration.yaml`.
  Limits: the Index shows Claude usage only, so launches by other providers are set against a proxy for market demand; periods are short and irregular; launches in 2025 are compared with growth measured in early 2025. npm counts include automated installs and miss native installers.
- **P4 screening proxies (open data).** From TED contract award notices (eForms, 2024 onward) for Swedish buyers in CPV divisions 72 and 48, per half-year:
  1. share of awards made directly, without competition, with the justification that only one supplier can deliver for technical reasons or exclusive rights, or that the award concerns additional or repeated services from the original supplier (BT-136);
  2. share of lots that received a single bid, and the median number of bids (BT-759);
  3. share of awards won again by a winner of the same buyer's previous award in the same CPV group (matched on organization numbers).
  In-house competence is the number of Data/IT job ads from the buyer's organization number in JobTech historical ads, 2023 to 2024. The divergence test compares buyers above and below the median of job ads per award. All P4 proxies are screening evidence: they show whether the predicted pattern appears, but call-offs from framework agreements are missing and size is only partly controlled.
- **P5 screening proxies (open data).**
  1. Contract modifications: TED contract modification notices (eForms, 2024 onward) for IT services and software (CPV 72, 48) across the EU, per half-year. The proxy is the share justified as additional works, services or supplies from the original contractor (BT-200, `add-wss`), the ground under which a buyer extends a contract because changing supplier is not feasible. The series is EU-wide because Swedish buyers publish very few such notices.
  2. Renewal prices: successive Swedish award notices from the same buyer in the same CPV group. Notices within 120 days are treated as one procurement round; awards at least 270 days apart are compared. The real ratio is the value ratio divided by the change in Eurostat's services producer price index for NACE J62 (Sweden, 2021 = 100), trimmed to 0.1 to 10. The prediction is a higher median ratio when the incumbent wins again, and more so for buyers with less in-house IT hiring. Results are shown with sensitivity to the round and gap windows (90/180, 120/270, 180/365 days). Groups with fewer than 20 pairs are flagged as too small to read.
- **Procurement context (P4, P5).** TED notices from Swedish buyers with CPV divisions 72 and 48 since January 1, 2023. Call-offs from framework agreements are added when the requested data arrive.
- **Hiring context (P4).** Monthly counts of Data/IT job ads and of ads mentioning AI in JobTech historical ads.

## 4. Known limitations
- The panels contain US-listed firms only, and gross margins are a partial signal of retained surplus.
- The model-price archive starts in December 2026, so P2 cannot be read until prices have been observed over time.
- The P3 launch log has one coder. The Economic Index covers Claude usage only.
- P4 and P5 miss call-offs from framework agreements until the requested data arrive. P5 renewal pairs are few.
- Token counts come from each provider's tokenizer and are not strictly comparable across providers.

## 5. Deviations
Any change to an indicator, threshold, window, panel, or source after registration is recorded in `docs/changelog.md` with its date and rationale, and the monitor shows readings under both the registered and the changed specification for at least one evaluation window.

## 6. Change log
See `docs/changelog.md`.
