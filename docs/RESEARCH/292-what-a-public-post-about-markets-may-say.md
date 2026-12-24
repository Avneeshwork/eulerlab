# 292 — What may an unregistered person in India post about markets?

**Date:** 2026-12-24 · **Confidence:** medium. SEBI's own pages were found, but the circular's PDF was not opened; the wording below comes from law firms' and newspapers' summaries. **This is not legal advice.**

## Question

The content agent (ADR-248) writes drafts for the operator to post. What must a draft never contain if the operator is not registered with SEBI?

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| SEBI circular SEBI/HO/MIRSD/MIRSD-PoD-1/P/CIR/2025/11, 29 Jan 2025 (title page only) | https://www.sebi.gov.in/legal/circulars/jan-2025/details-clarifications-on-provisions-related-to-association-of-persons-regulated-by-the-board-miis-and-their-agents-with-persons-engaged-in-prohibited-activities_91356.html | 2026-12-24 | Primary, title only |
| Fox Mandal on that circular | https://foxmandal.in/news/cutting-ties-with-finfluencers-sebi-distinguishes-between-education-advice/ | 2026-12-24 | Law firm |
| King Stubb & Kasiva on unregistered claim makers | https://ksandk.com/newsletter/sebi-unregistered-investment-claim-makers/ | 2026-12-24 | Law firm |
| Circular of 8 May 2026 on price data for education | https://taxguru.in/sebi/norms-sharing-usage-price-data-educational-purposes.html | 2026-12-24 | Reprint |
| Common Advertisement Code, consultation of 23 Jun 2026 | https://www.sebi.gov.in/sebi_data/attachdocs/jun-2026/1782210871344.pdf | 2026-12-24 | Primary |
| Common Advertisement Code as notified on 8 Oct 2026 | https://ksandk.com/capital-markets/sebi-common-advertisement-code-2026/ | 2026-12-24 | Law firm |
| PaRRVA, verified past performance | https://www.business-standard.com/markets/news/sebi-parrva-framework-performance-verification-deadlines-126042901492_1.html | 2026-12-24 | News |

## Findings

1. **Education is allowed; advice is not.** Without registration a person may not recommend a security, and may not claim returns or performance, openly or by hint.
2. **Prices used for teaching must be at least 30 days old** from 1 July 2026 (it was three months before).
3. **The advertisement code binds registered firms**, not this project: no testimonials, no guaranteed or risk-free returns, charts with source and date. It is a good floor to hold to anyway. It starts 180 days after the October 2026 gazette.
4. **Past performance may be shown only once verified** (PaRRVA), and only by registered advisers and analysts.

## Not found

- Anything that says how a **backtest** shown by an unregistered person is treated. Taken as a performance claim, which is the careful reading.
- The full text of the 2025 circular. One page on finfluencers (legal500) could not be opened.

## Decision

A draft names no listed stock, gives no advice, and carries no return or performance figure, backtests included. Every draft ends with a line saying it is education and that the writer is not registered. Drafts are written from the project's documents, never from prices, so the 30-day rule has nothing to catch. The rule is enforced in code (`agents/content_rules.py`) and a person approves each draft.

## Open questions

- Is the operator registered with SEBI, or going to be? A-226 assumes not.
- If a subscription product is launched (issue #112), marketing it needs a lawyer's reading, not this note.
