# 210 — Where to get India's official macro numbers, and when each was first known

**Date:** 2026-11-28 · **Confidence:** high on what each endpoint returned; medium on release times before 2025 and on the 2026 base launch dates; low on terms (no API terms page found)

## Question

T-4254 and T-4256: hold CPI, WPI, IIP, GDP, RBI data, GST, core sector, trade, fuel and power demand from official sources, stamped with when each number was first public, so strategies and the stock research agent can use them without look-ahead. Research 004 (2026-08-18) found MoSPI and the Office of Economic Adviser unreachable or form-bound.

## Sources (fetched 2026-11-28 from the Mac unless marked search)

| Source | URL | Result |
|---|---|---|
| MoSPI eSankhyiki API | `https://api.mospi.gov.in/api/cpi/getCPIIndex`, `/api/cpi/getCPIData`, `/api/iip/getIipData`, `/api/wpi/getWpiRecords`, `/api/rbi/getRbiRecords` | 200, JSON, no key. `{"data": [...], "meta_data": {"totalPages": N}, "statusCode": true}` |
| MoSPI's own API client | `https://github.com/nso-india/esankhyiki-mcp` (`mospi/client.py`, `swagger/*.yaml`, `definitions/rbi_definitions.json`) via `gh api` | MIT. The endpoint list and every parameter name used here |
| MoSPI API manuals | `https://api.mospi.gov.in/API/CPI%20API%20User%20Manual.pdf`, `https://esankhyiki.mospi.gov.in/API/WPI%20API%20User%20Manual.pdf` (search) | Describe signup and login. The data endpoints answered without either |
| IIP release change | `https://mospi.gov.in/sites/default/files/press_release/NEW_timeline_IIP_press_release_17.04.25.pdf`, `https://pib.gov.in/PressReleasePage.aspx?PRID=2132055` (search) | From 28 Apr 2025: the 28th of each month at 16:00, next working day if a holiday; previously the 12th, 42 days after the month |
| 2026 rebases | `https://taxguru.in/corporate-law/2026-indias-base-year-key-economic-indicators.html`, `https://www.angelone.in/news/economy/new-series-of-gdp-cpi-and-iip-release-schedule-announced-for-2026` (search) | CPI base 2024 from 12 Feb 2026; IIP base 2022-23 scheduled 28 May, reported released 1 Jun 2026; WPI base 2022-23 on 15 Jun 2026 for May |
| RBI press releases | `https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx` (and `?prid=64057`) | 200. Weekly Statistical Supplement extract as HTML tables: forex reserves, bank credit and deposits, money stock, dated. Month listings by form post (`hdnYear`, `hdnMonth`) |
| RBI home page | `https://www.rbi.org.in/home.aspx` | 200. Policy repo 5.50%, SDF 5.25%, MSF 5.75%, CRR 3%, SLR 18%, T-bill cut-offs |
| RBI disclaimer | research 199 (`rbi.org.in/Scripts/Disclaimer.aspx`); `https://dbieold.rbi.org.in/DBIE/doc/disclaimer.html` (search) | Website: caching prohibited, inner links need permission. DBIE: reproduction allowed with the source acknowledged |
| GODL-India | `https://www.wikipedia.org/wiki/Template:GODL-India-text` (search) | Government data shareable with attribution (Gazette, Feb 2017) |
| Office of Economic Adviser | `https://eaindustry.nic.in` | No connection from the Mac (http 301, https timeout) |

## Findings

1. **MoSPI's API is the source.** CPI (2012 base to Dec 2025; 2024 base from Jan 2025), IIP (2011-12 to Mar 2026; 2022-23 from Apr 2023), WPI (2011-12 from Apr 2012 to Apr 2026; 2022-23 from Apr 2023), all-India, item level, plus 48 RBI tables. Page size is capped at 200 (100 for the 2024 CPI). A page takes about 2 s. Sizes: CPI 2012 all-India 13,104 records; CPI 2024 2,004 a month; IIP 5,544 and 1,806; WPI 2011-12 about 870 a month, 2022-23 about 1,140.
2. **It gives no release dates and only revised values.** `status: "F"` on old CPI rows; no first prints. So history before our capture can be timed only by the release calendar, and its values are today's. From 2026-11-28 the nightly capture stores each month as it lands, and any later change as a revision.
3. **Release calendar** (all IST, moved to the next session if on a weekend or NSE holiday): CPI the 12th of the next month at 16:00; WPI the 14th at 12:00; IIP the 28th of the next month at 16:00 from March 2025's data, before that the 12th of the month after next. A new base's numbers are known only from its launch, whatever month they describe.
4. **RBI's MoSPI tables are stale**: forex reserves monthly, dollar purchases, trade and NRI deposits end around mid-2025 in the API. Useful for history, not for a live signal.
5. **RBI's own pages give weekly first prints**: the WSS extract has the same tables in 2013, 2019 and 2026 (units moved from ₹ billion to ₹ crore), MPC resolutions state the repo rate decided, and the home page today's rates. The website disclaimer prohibits caching; the operator chose to collect anyway (2026-11-28, ADR-224).
6. **GDP** is at `/api/nas/getNASData` with `frequency_code=2` and one `indicator_code` per request (a list is refused): quarterly levels at current and constant prices, no growth rates, 2022-23 base from 2022-23 Q1, 2011-12 base to 2025-26 Q2.
7. **PPAC fuel consumption**: `https://ppac.gov.in/AjaxController/getConsumptionPetroleumProductsData` (POST `financialYear=2026-2027&reportBy=1&pageId=43`, found in the products-wise page's script) answers JSON by product and month, 2023-24 onwards; earlier years are an Excel file. **GST statistics** (`gst.gov.in/download/gststatistics`) answered "Request Rejected"; **Grid-India** reports are a JavaScript app.
8. **PMI** is S&P Global's and not open data. **Core sector and WPI from OEA** could not be reached.

## Decision

ADR-223 and ADR-224. Land MoSPI's pages as served (`landing/mospi/`), build a point-in-time table (`derived/india_macro/mospi.jsonl`) where each number is timed by our landing or, before capture began, by the rule above and marked `backfill_latest`, and expose named signals with a required `as_of`.

## What could not be found

- MoSPI's terms for the API itself.
- Any archive of first prints (vintages) for CPI, IIP or WPI. Without one, the backfill holds revised values.
- The exact first release date of each 2026 base: sources disagree for IIP (28 May or 1 Jun 2026). The later date is used.
- Whether MoSPI released on a government holiday that was not an NSE holiday. Those days are not moved.

## Open questions

- Second wave: GST (CBIC/PIB), core sector (PIB), PPAC fuel and Grid-India power.
- Consensus forecasts, needed for "surprise", are still unsourced (research 004).
