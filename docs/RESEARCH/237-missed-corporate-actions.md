# 237 — Corporate actions NSE's feed missed, 2015-2026

**Question.** Which of the liquid one-day jumps that no factor explains (ADR-228, `make adjust-audit`; 92 moves beyond -40% / +67% in names trading at least Rs 1 crore that day) were corporate actions, and what factor corrects each?

**Method.** One web search per action (2026-12-18), reading the result titles and, for the largest names, the page itself. The jump's date is the ex-date in our data. Factors:
- **Splits, bonuses, ETF unit splits, consolidations:** the exact ratio from the source (5 for a 1:5 split, 100 for a 1:100 unit split, 0.1 for a 10:1 consolidation).
- **Demergers:** the previous close divided by the ex-date open. Since NSE's special pre-open session for demergers, that open is the price NSE discovered for the remaining company. For the 2015-2017 demergers it is the first traded price, a weaker estimate (A-180).

**Sources.** Each row of `config/manual_price_factors.jsonl` added on 2026-12-18 names its source URL in `note`, all fetched or searched 2026-12-18. Pages read in full: Business Standard on Siemens (ex 2025-04-07), Raymond (2025-05-14), Piramal Enterprises (2022-08-30), ABFRL (2025-05-22, previous close Rs 269.15) and Tata Motors (record 2025-10-14); Kotak Neo on Vedanta (ex 2026-04-30, opened Rs 289.50, previous close Rs 773.60, both equal to our panel).

**Findings.**
- 81 actions confirmed. 80 added: 31 ETF unit splits (NIFTYBEES's was already in the file), 13 stock splits, 1 consolidation (AvenuesAI, formerly Infibeam, 10:1 in October 2026) and 36 demergers.
- Real moves, left raw: Yes Bank 2020-03-06, Jet Airways 2019-06-18 and 2019-06-20, DHFL (PIRAMALFIN) 2018-09-21, Infibeam (CCAVENUE) 2018-09-28.
- Action confirmed, but no factor added because its basis is unsound: Adani Enterprises 2015-06-03 (demerger; our ex-date open of Rs 573.30 is the old price, and the close is Rs 109.75); Patel Integrated Logistics 2021-10-28 (a rights issue, which needs its terms for the TERP factor).
- Not identified: GB Global 2016-09-22, AGI 2019-08-19. Rights entitlements (VINNY-RE, SEPC-RE3) are not shares and are left alone.

**Decision.** Add the 80 new rows to `config/manual_price_factors.jsonl`. Both factor stores read that file.

**Confidence.** High for the splits: each has an exact ratio and an exchange or aggregator record. Medium for the demergers: each has a sourced date, but the factor is estimated from our own open. Low for Thomas Cook (2019-12-05) and Anant Raj (2020-10-06): the restructuring is sourced but the ex-date only matches the price drop.

**Not found.** NSE's own corporate-action pages (nseindia.com cannot be reached from the cloud session). How each 2015-2017 demerger set its ex-date price. Moves under 40% and names under Rs 1 crore a day were not examined (T-4749).
