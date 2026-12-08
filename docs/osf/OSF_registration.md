# Thickening Monitor: registration of indicators, thresholds, and evaluation windows

Text for the OSF registration. With the "Secondary Data Preregistration" template, paste each section into the matching field. With an "Open-Ended Registration", paste the whole document into the summary field. Upload the files listed at the end.

## Title
Thickening Infrastructures: pre-registered open tests of seven propositions on how AI shifts and settles value in digital infrastructures

## Authors
Johan Magnusson, Daniel Dersén, Jonny Holmström, Andreas Nilsson

## Description
The paper "Thickening Infrastructures: How AI Shifts and Settles Value in Digital Infrastructures" develops seven propositions on how AI moves work, value, and control into the infrastructure layer, and on when that shift becomes durable inside adopting organizations. The Thickening Monitor tracks each proposition against open data and publishes its readings. This registration fixes the indicators, minimum effects, evaluation windows, comparison groups, and the rule by which each proposition is judged. All code and retrieved data are open in the monitor's repository.

## Hypotheses
- **P1 Functional thickening.** Where AI substitutes for a service's core cognitive work, the service provider's share of value declines. Indicator: median gross margin of listed firms that sell cognitive work minus that of firms anchored in proprietary data and regulated ratings. Prediction: the gap widens by at least 3 percentage points, comparing the mean of the last four quarters with the mean of 2023 to 2024. Window: January 1, 2025 to December 31, 2027.
- **P2 Economic thickening.** Lower task-adjusted prices induce delegation, and spending rises when use expands faster than prices fall. Indicator: weekly token volume (OpenRouter) times an index of model prices from a daily archive. Prediction: spending above 1.2 times its level in the first half of 2025 while prices fall. Window: January 1, 2025 to December 31, 2027.
- **P3 Epistemic thickening.** Providers with privileged usage information launch their own applications where demand grows. Indicator (screening): share of categorised first-party launches that fall in the top third of occupational groups by growth in AI usage over the two latest Anthropic Economic Index periods before the launch. Prediction: at least 60 percent, with at least 12 launches. Window: January 1, 2025 to December 31, 2028.
- **P4 Coupling.** Dependence becomes durable when integrations, contracts, and lost competence make switching costly. Indicator (screening): share of direct IT awards on grounds of lock-in (technical reasons, exclusive rights, additional or repeated services), Swedish public buyers with fewer IT job advertisements per award minus buyers with more. Prediction: at least 15 percentage points. Window: January 1, 2025 to December 31, 2029, first assessment December 31, 2027. Decisive test: call-offs from national framework agreements (requested from Kammarkollegiet and Adda).
- **P5 Dependency.** Bargaining power shifts toward providers as alternatives decline. Indicator (screening): median real value ratio of successive awards won by the incumbent, buyers with fewer IT job advertisements per award relative to buyers with more, deflated by Eurostat's producer price index for IT services. Prediction: at least 10 percent higher, with at least 20 renewal pairs in each group. Window: January 1, 2026 to December 31, 2029.
- **P6 Boundary condition.** Firms that control scarce complements retain more value. Indicator: the P1 comparison read from the protected side. Prediction: at least 2 percentage points in favour of anchored firms against 2023 to 2024. Window: January 1, 2025 to December 31, 2027.
- **P7 Bottleneck.** As models commoditize, value settles at compute, energy, and physical capacity. Indicator: median gross margin of compute-layer firms minus that of application-software firms. Prediction: the gap moves at least 10 percentage points in favour of compute against 2023 to 2024. Window: January 1, 2025 to December 31, 2027.

## Judgment rule
A proposition is supported when the predicted difference appears in the predicted direction, exceeds the minimum effect, and holds within the evaluation window. It is contradicted when the window has closed with enough observations to detect the minimum effect and the difference is absent or reversed. Otherwise it is too early to judge. Until a window closes, the monitor shows a reading (supported, not supported, or not yet testable). At the close, a reading of supported becomes supported, not supported becomes contradicted, and not yet testable remains too early to judge.

## Data
All sources are open and retrieved by code in the repository: SEC EDGAR XBRL company facts (P1, P6, P7), OpenRouter model list and Data API (P2), Anthropic Economic Index on Hugging Face, npm download counts, and a hand-coded launch log with sources (P3), Tenders Electronic Daily award and modification notices, JobTech historical job advertisements, and Eurostat producer prices (P4, P5), ENTSO-E day-ahead prices (P7, context). Licences and attribution are listed in `sources.yaml`. Each retrieval is stored as a dated snapshot.

## Prior knowledge of the data
The authors built the monitor and published screening readings for all seven propositions on December 8, 2026, before this registration. The thresholds and windows were set when the monitor was built and are adopted unchanged. The readings at registration were: P1 and P6 supported (gap change of 6.0 percentage points), P3 not supported (11 of 24 launches, 46 percent), P4 not supported (difference of 0.6 points), P7 not supported (change of 6.6 points), and P2 and P5 not yet testable. They are archived in `status-at-registration.json`.

## Analysis plan
Indicator construction is specified in `protocol.md`, the firm panels in `panel.md`, and all parameters in `preregistration.yaml`. Firm panels are frozen by the balanced-panel rule (gross margin in every quarter from 2022Q1 to 2026Q2, comparable cost of revenue, no major acquisition, with three named exclusions). P3 launches are coded by one author, the log is frozen at 33 entries on December 8, 2026, and later launches are added with their source. P4 and P5 buyers are linked to job advertisements by organization number.

## Deviations
Any change after registration is recorded in `changelog.md` with its date and rationale, and the monitor then shows readings under both the registered and the changed specification for at least one evaluation window.

## Files to upload
- `protocol.md`, `panel.md`, `changelog.md`
- `preregistration.yaml`, `sources.yaml`, `provider_events.csv`
- `status-at-registration.json`
- `monitor-code.zip` (the code at registration, with its commit reference)
