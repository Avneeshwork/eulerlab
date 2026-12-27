# 315 — What is a believable fair value for each kind of company?

**Date:** 2026-12-27 · **Confidence:** medium that the values are believable, high that they do not predict returns.
**Rebuild the tables:** `make fair-value-study`.

## In short

- The new values sit near the market: the typical company is 6% below its price, against 80% below before.
- Against 31 published analyst targets the middle distance is 27%, against 81% before. 15 of the 31 targets are inside our range.
- **They do not pick winners.** From 2018 to 2025 the new model ranked the next year's returns no better than chance, and no better than the old model or a plain P/E.
- Weak spots: large software companies come out too high (TCS 3,773 against a target of 2,443); Divi's, ABB, Nestle and Pidilite too low.

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Simply Wall St, the valuation section | https://support.simplywall.st/hc/en-us/articles/4751563581071-Understanding-the-Valuation-section-in-the-company-report | 2026-12-27 | Primary |
| Morningstar equity research methodology, June 2023 | https://s205.q4cdn.com/437373358/files/doc_downloads/2025/07/Morningstar-Equity-Research-Methodology-2023-06-14.pdf | 2026-12-27 | Primary |
| GuruFocus, GF Value | https://www.gurufocus.com/term/gf-value | 2026-12-27 | Primary |
| Alpha Spread, valuation back-test | https://www.alphaspread.com/stock-valuation-backtest | 2026-12-27 | Primary |
| Liu, Nissim and Thomas, Equity Valuation Using Multiples | https://business.columbia.edu/sites/default/files-efs/pubfiles/318/Equity_Valuation_Using_Multiples.pdf | 2026-12-27 | Paper |
| Damodaran, country default spreads and risk premiums | https://pages.stern.nyu.edu/adamodar/New%5FHome%5FPage/datafile/ctryprem.html | 2026-12-27 | Primary |
| Analyst targets | stockanalysis.com pages, and Simply Wall St for TCS; each with its day in `config/fair_value_targets.csv` | 2026-12-27 | Secondary |

## What platforms do

1. Simply Wall St picks the model by type: cash flows by default, return on equity for banks and insurers, dividends for some steady payers.
2. Morningstar fades high returns in about a year for a weak business and over 10 to 15 years or more for a strong one, and shows uncertainty.
3. GuruFocus uses the company's own past multiples, adjusted for growth.
4. Alpha Spread blends cash flows and multiples. Its page describes a past-returns test but showed no results.
5. In a large US study, multiples of forward earnings matched prices better than book-value models, and better inside an industry than across the market. We hold no forecasts, so ours use reported profits.

## What was wrong with the old model

- It began from book value for every company and ended any advantage in ten years.
- India's country risk was counted twice: once in the bond yield, once in the premium. Fixing that alone moved the typical value only from 79% to 77% below price.
- 77 of the 600 largest companies had no industry, Bharti Airtel, Axis Bank and Bajaj Finance among them. NSE's Nifty 500 list and the company's name now fill the gap.

## Measured settings

890 companies, growth in the years to 2020 and 2021 against the five that followed: only 0.1 to 0.3 of a company's difference from its kind carried over. The middle sales growth that followed was 10% a year for growth companies, 13% for industrial and 11% for cyclical.

**These replaced first guesses after one run of the past-years test, although the plan said settings would be fixed before it.** The test hardly moved. A rule for companies with almost no profit (margin under 1%) was also added after a run, because their values were absurd, not because of returns.

## Results

| Industry | Companies | Typical gap to price | Within 25% | Within 50% | Old model's typical gap |
|---|---|---|---|---|---|
| All | 596 | -6% | 38% | 68% | -80% |
| Automobiles | 47 | -6% | 32% | 68% | -82% |
| Banks | 29 | 17% | 55% | 83% | -36% |
| Business services | 8 | 12% | 38% | 62% | -72% |
| Capital goods | 93 | -18% | 37% | 62% | -85% |
| Capital markets | 23 | -18% | 52% | 87% | -83% |
| Cement and building materials | 11 | -19% | 55% | 73% | -72% |
| Chemicals | 32 | 1% | 31% | 53% | -76% |
| Construction | 13 | -1% | 46% | 92% | -73% |
| Consumer durables | 29 | 5% | 52% | 79% | -83% |
| Consumer goods | 30 | -3% | 40% | 67% | -81% |
| Consumer services | 34 | -13% | 29% | 53% | -85% |
| Diversified | 2 | 0% | 0% | 100% | -61% |
| Farm products | 6 | -1% | 33% | 83% | -77% |
| Healthcare | 65 | -23% | 34% | 75% | -84% |
| Holding companies | 5 | 25% | 20% | 60% | -53% |
| Infrastructure | 2 | -22% | 100% | 100% | -75% |
| Insurance | 11 | -4% | 18% | 55% | -84% |
| Lenders | 37 | 23% | 38% | 70% | -57% |
| Metals and mining | 21 | -2% | 52% | 76% | -63% |
| No industry | 1 | -92% | 0% | 0% | -98% |
| Oil, gas and coal | 19 | 23% | 32% | 37% | -29% |
| Power and utilities | 18 | -10% | 39% | 72% | -69% |
| Property | 13 | -18% | 31% | 54% | -84% |
| Software and IT services | 26 | -5% | 35% | 69% | -74% |
| Telecom | 5 | -14% | 40% | 60% | -83% |
| Textiles | 7 | -20% | 43% | 71% | -84% |
| Transport | 9 | -38% | 11% | 44% | -90% |

| Year | Method | Rank correlation | Cheap fifth less dear fifth, next 12 months |
|---|---|---|---|
| 2018 | new | -0.05 | -3% |
| 2018 | old | -0.10 | -6% |
| 2018 | plain P/E | -0.19 | -17% |
| 2019 | new | -0.05 | -2% |
| 2019 | old | -0.09 | -16% |
| 2019 | plain P/E | -0.11 | -8% |
| 2020 | new | +0.06 | 1% |
| 2020 | old | +0.07 | 21% |
| 2020 | plain P/E | +0.07 | 24% |
| 2021 | new | -0.10 | -12% |
| 2021 | old | -0.01 | -3% |
| 2021 | plain P/E | -0.03 | -2% |
| 2022 | new | +0.16 | 26% |
| 2022 | old | +0.21 | 26% |
| 2022 | plain P/E | +0.27 | 40% |
| 2023 | new | +0.10 | 8% |
| 2023 | old | +0.17 | 23% |
| 2023 | plain P/E | +0.19 | 33% |
| 2024 | new | +0.03 | 2% |
| 2024 | old | +0.02 | 1% |
| 2024 | plain P/E | +0.03 | 0% |
| 2025 | new | +0.01 | -7% |
| 2025 | old | +0.03 | 5% |
| 2025 | plain P/E | +0.01 | -0% |
| Average | new | +0.019 (error 0.030) | 2% |
| Average | old | +0.039 (error 0.039) | 6% |
| Average | plain P/E | +0.031 (error 0.053) | 9% |

| Company | Price | Analysts' target | Our value | Our range | Old model |
|---|---|---|---|---|---|
| TCS | 2,630 | 2,443 | 3,773 | 2,689 to 6,592 | 833 |
| RELIANCE | 1,271 | 1,610 | 1,030 | 782 to 1,579 | 493 |
| HDFCBANK | 874 | 973 | 947 | 635 to 1,396 | 405 |
| ICICIBANK | 1,668 | 1,770 | 1,477 | 957 to 2,303 | 600 |
| SBIN | 1,119 | 1,235 | 1,414 | 857 to 2,667 | 729 |
| BAJFINANCE | 1,095 | 1,170 | 835 | 465 to 1,126 | 238 |
| INFY | 1,164 | 1,199 | 1,997 | 1,348 to 3,673 | 468 |
| HCLTECH | 1,529 | 1,270 | 1,756 | 1,200 to 2,859 | 401 |
| WIPRO | 194 | 176 | 272 | 178 to 394 | 93 |
| HINDUNILVR | 2,180 | 2,418 | 2,502 | 1,531 to 4,001 | 316 |
| ITC | 299 | 325 | 464 | 280 to 936 | 102 |
| NESTLEIND | 1,289 | 1,506 | 890 | 428 to 1,461 | 175 |
| SUNPHARMA | 2,043 | 2,108 | 1,876 | 1,739 to 2,137 | 391 |
| DIVISLAB | 12,920 | 10,325 | 4,343 | 3,565 to 6,118 | 692 |
| APOLLOHOSP | 9,576 | 10,086 | 7,871 | 5,408 to 12,964 | 945 |
| MARUTI | 13,653 | 14,648 | 18,005 | 15,144 to 23,541 | 3,620 |
| EICHERMOT | 8,460 | 8,351 | 8,298 | 5,572 to 12,267 | 1,476 |
| BEL | 427 | 497 | 364 | 226 to 471 | 54 |
| ABB | 7,434 | 7,035 | 3,891 | 2,738 to 6,298 | 396 |
| LT | 4,261 | 4,539 | 3,295 | 2,159 to 4,222 | 766 |
| TITAN | 4,784 | 5,523 | 4,046 | 2,537 to 5,485 | 434 |
| ASIANPAINT | 2,611 | 3,023 | 2,118 | 1,498 to 3,006 | 324 |
| DMART | 3,477 | 4,228 | 2,667 | 2,101 to 3,218 | 358 |
| TATASTEEL | 160 | 217 | 169 | 160 to 176 | 59 |
| HINDALCO | 924 | 1,117 | 1,117 | 774 to 1,466 | 489 |
| ONGC | 218 | 287 | 394 | 231 to 581 | 262 |
| ULTRACEMCO | 12,113 | 13,644 | 9,370 | 6,506 to 12,457 | 2,210 |
| PIDILITIND | 1,636 | 1,659 | 1,080 | 547 to 1,837 | 156 |
| NTPC | 319 | 426 | 517 | 346 to 795 | 188 |
| BHARTIARTL | 2,021 | 2,319 | 1,759 | 879 to 3,625 | 259 |
| DLF | 810 | 819 | 636 | 469 to 864 | 115 |

Middle distance from the target, ours: 27%

Middle distance from the target, the old model's: 81%

Targets inside our range: 15 of 31

By group, the average rank correlation of the new model was +0.13 for lenders and between -0.01 and +0.03 for every other group. The old model gave lenders +0.16.

## Read these before trusting a number

- Two of the three estimates use market prices, and the third is divided by its industry's usual gap to price. **Being near the price is partly by design**, so the first table shows the values are believable, not that they are right.
- That division is why large software companies look high. TCS is worth 2,427 on the textbook sum at the 24 December close; its industry's usual gap (35%) turns that into 6,914. The last five years hold much higher software prices than today's.
- Industry labels are today's. Companies that failed before 2026 are missing. Returns leave dividends out. One bond yield (7.27%) is used for every year.
- A target is an opinion a year ahead, and is a check only, never an input. Targets are 3 to 87 days older than the reading.
- "Within 25%" and "Within 50%" are distances from the price.

## Not found

- Insurers' embedded value, developers' projects and the stakes of holding companies are not held, so those get market checks only.
- No analyst forecasts are held.
- A published past-returns record for any platform's fair value.
