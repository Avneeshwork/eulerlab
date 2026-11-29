# 212 — Core sector, GST and power demand: where the official numbers are

**Date:** 2026-11-29 · **Confidence:** high for the sources and their formats; medium for the GST naming patterns (they change)

## Question

T-4735: official, timestamped sources for the eight core industries, monthly GST collections and daily power demand, after research 004 and 210 found them unreachable.

## Sources (all fetched 2026-11-29 from the Mac)

- OEA home, archive: `https://eaindustry.nic.in/`, `https://eaindustry.nic.in/ici_press_release_archive.asp` (186 releases, `archive_data/ici_press_release/IPR_YYYY_MM.pdf`, April 2011 to September 2026); newest `eight_core_infra/Press_Release_ICI_20261120.pdf`; data files `eight_core_infra/Core_Industries_2022_23_20261120.xlsx`, `Core_Industries_2011_12_20260720.xlsx`.
- GSTN reports: `https://tutorial.gst.gov.in/downloads/news/<name>.pdf`, e.g. `revenue_report_oct24.pdf`, `approved_monthly_gst_data_for_publishing_june_2025.pdf`, `net_revvenue_gst_oct_2025.pdf`, `for_publishing_monthly_gst_data_for_apr_2026.pdf`, `final_for_publishing_july_2026_monthly_gst_revenue_report.pdf`, `aug_2026_gst_revenue_report_final_for_publishing_monthly.pdf`, `final_gst_revenue_report_for_publishing_monthly_sep_2026.pdf`, `gst_revenue_report_final_for_publishing_oct_2026.pdf` (names from web search results, each fetched). Also `offlineutilities/gst_statistics/9YearsReport.pdf` (payments by month, 2017-2026; not used).
- Grid-India: `https://grid-india.in/en/reports/daily-psp-report` (React app, `assets/index-CO5t6Yxl.js`); API `https://webapi.grid-india.in/api/v1/page` (`_relPath` → `FileType` `DAILY_PSP_REPORT`), `file/get-period`, `file` (`_source=GRDW`, `_type`, `_fileDate=2026-27`, `_month=00` for the year); files at `https://webcdn.grid-india.in/<FilePath>`.
- RBI meeting schedules: press releases titled "Meeting Schedule of the Monetary Policy Committee for 20YY-YY" (2017-18 on) and "... Rescheduled" notices, found on the month listings already landed (prid 62422 for 2026-27).

## Findings

1. **OEA was never down.** Its server sends its certificate without the Let's Encrypt YR1 intermediate; curl and Python refuse the chain, which looked like a dead host in research 004 and 210. With the intermediate pinned (SHA-256 `13:94:96:34:...:8D:3F`) and partial-chain verification, every page answers.
2. Each OEA release has the last 13 months of index and YoY growth by industry. Base 2004-05 to 2016-17's releases, 2011-12 to mid-2026, 2022-23 (with iron ore, nine industries) from the October 2026 release. Releases from 2020 carry "Dated:", from 2023 an embargo hour (17:00). Until mid-2025 the release was the last working day of the next month (June 2020's on 31 July 2020); now the 20th. At least one release (June 2013) is a scan with no text: a gap.
3. **GST**: PIB stopped monthly GST releases in mid-2024; GSTN's report replaced it, published on the 1st. The statistics page that links the reports (`gst.gov.in/download/gststatistics`) and GSTN's news pages answer with an F5 bot challenge. The file server does not. Names follow about a dozen patterns; `ingest/gstn.py` tries them in turn (a 404 costs one request). Each report has the month and the same month a year before.
4. **Grid-India**: one PDF per day (and Excel from 2022). Page two's all-India summary is the same six-column block in 2014, 2017, 2019, 2022 and 2026; its row labels are images, so rows are read by position and range-checked. Files before 2025 were re-uploaded in April 2025 and February 2026, so the upload stamp is a publication time only for recent days.
5. Not found: a Grid-India monthly figure in a machine-readable file (the monthly report is a 70-page PDF); GSTN reports before mid-2024 (PIB releases, not collected); a source for PMI (S&P Global, proprietary).

## Decision

ADR-226. Sources as above, timed by their own dates where they state them; rules A-173 to A-175 otherwise.

## Open questions

- GST history before June 2024 from PIB's releases (T-4740).
- Whether the YR1 intermediate stays OEA's issuer; a renewal under another intermediate fails loudly ("certificate verify failed"), not silently.
