# 211 — Does the Indian market move on macro release days?

**Date:** 2026-11-29 · **Confidence:** medium (counts are small for GDP, policy and fuel; no forecasts, so not a surprise study)

## Question

Which official releases move Nifty 50 and Nifty Bank, so the Economy tab can say which numbers matter on the day.

## Sources

- Releases and their public times: `derived/india_macro/` (research 210, ADR-223, ADR-224). Before 28 Nov 2026 MoSPI's times are the release calendar's, erring late (A-165); RBI's are its own press-release dates.
- Index closes: `derived/index_history.jsonl` (NSE index files, 2015 onwards).
- Window: `constitution.research_window()`, 2005-01-01 to 2025-12-31; the index file starts in 2015, so in practice 2015-2025, 3,418 sessions. Nothing after 2025 was read.

## Method

`india_macro/study.py`. Each print's reaction session is the first session whose 15:30 close is after the print became public (17:30 prints react the next session; WPI at noon the same day). A new base's back data, published on one day, counts once. Size: the mean absolute close-to-close move on reaction sessions against all other sessions. Direction: the print against the previous print (not a forecast). Description only; nothing traded, no rule fitted, no trial added.

## Findings (Nifty 50; Bank in brackets)

| Release | Prints | Move vs an ordinary day | Notes |
|---|---|---|---|
| GDP | 45 | 1.23x (1.20x) | 33% of reaction days move over 1%. Lower GDP growth than the last print: mean +0.48% (t 1.96); higher: −0.24% (t −1.07) |
| RBI weekly statistics | 712 | 1.23x (1.21x) | Reacts on Mondays, which move more after any weekend; not separable here |
| RBI policy | 76 | 1.00x (1.08x) | Cuts −0.28% (n 18, t −1.66), hikes +0.21% (n 10), holds +0.03% |
| CPI | 129 | 0.92x (0.92x) | Quieter than usual |
| WPI | 104 | 0.88x (0.91x) | |
| IIP | 104 | 0.87x (0.94x) | |
| Fuel demand | 19 | 0.88x (0.71x) | Too few prints to say |

1. **Monthly prints (CPI, WPI, IIP) do not move the index on the day.** Their reaction sessions are slightly quieter than average.
2. **GDP days move about a quarter more than usual,** and a weaker print has gone with a higher Nifty, not a lower one (t ≈ 2, small sample; it may reflect rate-cut expectations, not tested).
3. **Policy days are ordinary for Nifty and a little busier for Nifty Bank.** Cuts have gone with falls more often than not (t −1.7).
4. VIX falls on CPI, IIP, GDP and policy days (by 0.05-0.27 points on average) and rises on Mondays.

## Decision

Shown on the Economy tab (ADR-225) as context. No strategy follows from it; a GDP-day or policy-day rule would have to be written as a hypothesis card and gated.

## What could not be done

- No consensus forecasts, so no surprise measure (research 004).
- Index history before 2015 is not in the file read.
- Release times before capture are estimated late; a release a day earlier than its rule would put the reaction one session late.

## Open questions

- Sector indices (Nifty Realty, Auto, FMCG) on CPI and policy days.
- Whether the GDP direction result holds on the 2005-2014 index closes in the pre-2015 history file.

## Update 2026-11-29 (T-4739)

The study now also gives each release's move ratio for twelve NSE sector indices (Auto, Bank, Energy, Financial Services, FMCG, Infrastructure, IT, Media, Metal, Pharma, PSU Bank, Realty) and adds the core sector, GST and power-demand releases (ADR-226). Correction: the stored index closes start on 2012-02-21, not 2015 as "Sources" above says, so the 3,418 sessions were already 2012-2025; no earlier index closes exist (research 194). Sector leaders on release days (ratio to their own ordinary days): GDP moves Metal 1.36x and FMCG 1.24x; the core-sector release (143 prints) moves Nifty 1.09x and Metal 1.19x; WPI moves IT 1.22x; GST (14 prints) moves Realty 1.22x, too few prints to trust. Power demand has no complete month in the window yet.
