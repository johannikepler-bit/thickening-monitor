# Change log

Every change to indicators, thresholds, evaluation windows, firm groups, or sources is recorded here with its date and rationale. After registration, no change is made without an entry.

| Date | Proposition | Change | Rationale |
|---|---|---|---|
| December 8, 2026 | All | Repository created. Connectors for OpenRouter model prices, Epoch AI, SEC EDGAR, TED, JobTech, and Eurostat run on live data. | Move from the illustrative prototype to live tracking. |
| December 8, 2026 | P2 | Daily archive of model prices starts. | No open source keeps the history of model prices. |
| December 8, 2026 | P1, P6, P7 | Draft firm groups defined in `config/preregistration.yaml`. | To be confirmed by the authors before registration. |
| December 8, 2026 | P4, P5 | Call-off data requested from Kammarkollegiet and Adda. | Call-offs from framework agreements are not advertised and are missing from notice data. |
| December 8, 2026 | P1, P6, P7 | Balanced firm panels replace fixed firm lists. Firms are drawn from candidate pools by a stated rule (gross margin in every quarter 2022Q1 to 2026Q2, comparable cost of revenue, no major acquisition). See `docs/panel.md`. | Medians over changing firm sets moved because firms entered and left the sample. |
| December 8, 2026 | P1, P6, P7 | Fourth fiscal quarters derived as the annual figure minus the first three quarters. Fiscal quarters assigned to the calendar quarter that contains their midpoint. | Fourth quarters are often reported only in annual filings, and quarters ending a few days into the next calendar quarter were misplaced. |
| December 8, 2026 | P1 | Coursera excluded after its combination with Udemy (closed May 11, 2026). | Change in revenue base. |
| December 8, 2026 | P4 | Open-data screening proxies added: lock-in direct awards (BT-136), single-bid lots (BT-759), incumbent re-wins, and in-house IT hiring by public employers (JobTech, by organization number), with a divergence test between buyers with more and less in-house hiring. | P4 moves from awaiting data to screening on open data while call-off data are requested. |
