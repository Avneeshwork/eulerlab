# 203 — How far back NSE filings are machine-readable (fundamental_live)

**Date:** 2026-11-21 · **Confidence:** high for NSE (every quarter swept); BSE not checked

## Question

Can a public fundamentals dataset (no Screener data) be built from NSE/BSE filings, how far
back is it machine-readable, and how much PDF reading would the gaps need?

## Sources (fetched 2026-11-21)

- `https://www.nseindia.com/api/corporates-financial-results?index=equities&period=Quarterly&from_date=..&to_date=..`:
  swept every filing quarter 2006 to 2026, and per symbol (`&symbol=TCS`), which returns
  the full history from 2005 in one answer.
- `https://www.nseindia.com/api/integrated-filing-results?index=equities&symbol=..&type=Integrated%20Filing-%20Financials`:
  found by watching the network calls of NSE's integrated-filing page. 31,478 filings, from
  the December 2024 quarter.
- `https://www.nseindia.com/api/corporate-share-holdings-master?index=equities&symbol=..`:
  shareholding patterns with XBRL links.
- Real XBRL files read: TCS Sep-2024 (Ind-AS), HDFC Bank Sep-2024 (banking), Bajaj Finance
  Sep-2024 (NBFC), Valecha Engineering Sep-2026 (integrated), Alkem Sep-2026 and TCS
  2021-2026 (shareholding). Four are in `tests/fixtures/fundamental_live/`.
- NSE circular 02.04.2025 (via search, not fetched): Integrated Filing - Financials is
  submitted in XBRL on the day the results are filed as PDF.

## Findings

| Period end | XBRL | NSE HTML results page | Neither |
|---|---|---|---|
| 2007-2015 | 0 | 7,000-12,500 a year | 0 |
| 2016 | 4 | 14,583 | 1,269 |
| 2017 | 1,595 | 11,181 | 374 |
| 2018 | 9,933 | 0 | 1,771 |
| 2019 | 11,492 | 0 | 1,777 |
| 2020 | 14,108 | 0 | 8 |
| 2021 | 14,372 | 0 | 215 |
| 2022 | 15,037 | 0 | 12 |
| 2023 | 16,779 | 0 | 14 |
| 2024 | 18,110 | 0 | 67 |

- The September and March XBRL files also carry the balance sheet and cash flow (TCS
  Sep-2024: 223 elements). Before FY2019 no filing has a balance sheet; before FY2020 none
  has a cash flow. Those exist only in annual reports.
- A results XBRL file holds the current period only (quarter, year to date, period-end
  instant). The March quarter's file is also the annual one (same URL in both listings).
- From the December 2024 quarter results are in the integrated-filing listing. Its XBRL uses
  the `in-capmkt` namespace but the same element names.
- Shareholding XBRL has three generations of context names (`<Category>I` before Sep 2022
  and after, `<Category>_ContextI` from mid-2025), and the filed percentage is a fraction
  in some years and a percent in others. Share counts are consistent, so percentages are
  computed from them.
- "Neither" rows carry no PDF link in the listing. A PDF would have to be found through
  the announcements feed.

## Decision

Operator, 2026-11-22: the last five years only (period ends from 2021-03-31), filings only,
gaps blank, and only a little free PDF reading. In that window XBRL covers about 99% of
filings; about 300 filings a year have none. ADR-220.

## Could not find

- BSE's equivalent listing (research 005 also failed). Not needed for NSE-listed stocks.
- Lease liabilities as their own element in the results XBRL. Screener counts them as
  borrowings (TCS: Screener ₹11,808 cr, filing ₹0), so borrowings differ by definition.
