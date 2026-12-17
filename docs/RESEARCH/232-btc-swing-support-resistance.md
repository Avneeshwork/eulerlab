# 232 — BTC swing support and resistance: daily and 4h levels, 1h entries, Delta Exchange India costs

**Date:** 2026-12-17 · **Confidence:** high that none of the five passes its pre-registered bar; low on the check-year profits (16 to 67 trades, t under 1)

**Result first: all five rules FAIL discovery** (Oct 2021 to Dec 2025, at Delta Exchange India costs). Three of them (W3, W4, W5) made money in the check year, but each made 29 to 67 trades with t under 1.0, and all three lost over the four years before. By the rule set before the run, they are dead and are not tuned.

## Question

Research 231's intraday rules had moves of a few bps against 14-22 bps of cost. The operator chose a second round on a larger scale (4h and daily levels, 1h entries, holds of days). Operator, 2026-12-17: "keep delta exchange india trading cost in mind".

## Sources (fetched 2026-12-17)

- Delta Exchange India, *Fees on Options and Futures Trading*: futures taker 0.05%, maker 0.02% of notional, no cap. https://deltaexchangeindia.freshdesk.com/support/solutions/articles/80001177864-fees-on-options-and-futures-trading
- Delta Exchange blog, *How to minimize your crypto trading fees*: "18% GST is levied on trading fees on FIU-registered Indian platforms"; a 0.05% taker fee becomes about 0.059%. https://www.delta.exchange/blog/how-to-minimize-your-crypto-trading-fees-and-keep-more-profit
- Delta Exchange India, *Is there 1% TDS on trades that I make?*: "The 1% TDS is not applicable on transactions made in the futures and options segment" (modified 2024-05-31). https://deltaexchangeindia.freshdesk.com/support/solutions/articles/80001132760-is-there-1-tds-on-trades-that-i-make-
- The S/R and exit papers are research 231's. New in this round: Kaminski and Lo (2014) for W4's stop-only exit; Hudson and Urquhart (2021, *Technical trading and cryptocurrencies*, Annals of Operations Research 297) cited for W2's daily-frequency trend family. Its page was behind a bot wall, so the abstract was not read here.

**Not found:** Delta India's funding-rate history; the 30% tax on gains (A-006) is not modelled. No peer-reviewed test of volume-profile levels.

## Method

`strategies/studies/crypto_sr_swing.py` on `intraday/crypto_sr.py` (research 231). `make crypto-sr-swing CSV="old new"`.

- **Data:** BTCUSDT 1-minute bars from the crypto store, 2021-08-01 to 2026-12-14 (2,824,810 bars; three Binance outages of 80-270 minutes, S-027). The store has no BTC before August 2021, so discovery starts 2021-10-01, not 2021-01-01. The cards were amended for this before the first run.
- **Levels:** swing pivots with 3 bars each side on daily and 4h bars, known 3 bars later; 2+ touches; expiry 90 days (daily) and 30 days (4h). W5's levels are the three highest peaks of a 30-day volume-at-price histogram of 1h bars, rebuilt at each daily close.
- **Fills:** signals at 1h closes (W3 at 4h closes), filled at the next minute's open; exits walked minute by minute, stop first; trailing stops move at 4h closes. A trade with its stop or fixed target nearer than 1% is skipped.
- **Costs per side (primary): Delta taker 0.059%** (0.05% + 18% GST) plus 1 bp slippage (2 on stops), plus funding at 0.01% per 8 hours held, charged to either side (A-177). Also gross, Delta maker (0.0236%), Delta at 2x and Binance spot.
- **Pass bar (pre-registered, H-0358 to H-0362):** at Delta taker costs with funding, mean net > 0, positive in both halves, positive at 2x costs, positive in 3 of the 5 years 2021-2025, and gross above a random-entry control with the same exits. Then the check year (2025-12-15 to 2026-12-14, the year research 231 used) is run once for all five.
- BTC rose 102% over discovery and fell 49% over the check year.

## Findings

Delta taker is the primary cost. "Random" is the rule's own exits from random 1h closes, gross.

| Period | Rule | Trades | Gross bps | Random gross | Delta maker | Delta taker (t) | Total | Max DD | Sharpe | Halves |
|---|---|---|---|---|---|---|---|---|---|---|
| Discovery | W1 daily/4h bounce (H-0358) | 285 | −35.8 | −20.2 | −50.6 | −59.0 (−2.48) | −85% | −90% | −1.19 | −103 / −15 |
| Discovery | W2 daily breakout, 1h retest (H-0359) | 94 | −1.4 | −43.2 | −17.0 | −25.1 (−0.52) | −28% | −44% | −0.25 | −7 / −48 |
| Discovery | W3 4h failed break (H-0360) | 175 | −16.9 | +30.8 | −27.0 | −35.4 (−1.53) | −50% | −60% | −0.73 | −70 / +9 |
| Discovery | W4 trend pullback (H-0361) | 300 | +25.9 | +28.8 | +7.7 | −1.1 (−0.03) | −40% | −67% | −0.02 | −25 / +22 |
| Discovery | W5 volume node (H-0362) | 129 | −11.2 | −0.2 | −23.2 | −32.0 (−1.01) | −39% | −52% | −0.50 | −23 / −41 |
| Check | W1 | 60 | −12.9 | +73.3 | −28.9 | −37.3 (−0.83) | −23% | −27% | −0.83 | −6 / −69 |
| Check | W2 | 16 | +8.3 | +107.6 | −7.3 | −15.4 (−0.14) | −4% | −12% | −0.15 | +27 / −69 |
| Check | W3 | 29 | +47.7 | −0.7 | +37.3 | +28.7 (0.65) | +8% | −7% | 0.65 | −17 / +85 |
| Check | W4 | 67 | +52.1 | −1.4 | +33.8 | +24.9 (0.46) | +11% | −26% | 0.46 | −2 / +53 |
| Check | W5 | 30 | +69.9 | −6.2 | +59.3 | +50.4 (0.99) | +15% | −15% | 0.98 | +107 / +0 |

1. **No rule passes discovery.** Only W4 makes money gross (+25.9 bps a trade over 300 trades, t 0.77). That is no better than its own exits from random entries (+28.8), and it is about zero after Delta costs (−1.1). The level entry adds nothing over "be in BTC with a 1.5 ATR stop for 5 days in the daily trend".
2. **Bounces lose at every scale.** W1 lost 36 bps a trade gross over four years, worse than random. Its event study is negative at 4 h to 5 days. Research 231's 1h bounce failed the same way.
3. **The check-year profits are not evidence.** W3, W4 and W5 made +25 to +50 bps a trade, but on 29, 67 and 30 trades with t of 0.65, 0.46 and 0.99. W3 and W5 lost through 2022-2025. W5 made almost all of it in the first half of the check year (+107 bps, then +0).
4. **Delta costs are lower than Binance spot but do not decide anything.** A Delta taker round trip is about 14 bps before funding, against 22 on Binance spot; funding adds 3 bps a day held. Research 231's intraday rules lose 12 to 19 bps a trade at Delta taker costs (re-run with `DELTA_TAKER` added; their other numbers are unchanged).
5. **Ten BTC S/R rules have now been tried** (H-0353 to H-0362). The best gross result in either round is about what random entries with the same exits earn.

## Decision

All five are rejected. Nothing goes to the gate or to paper. On BTC minute data, price-only support/resistance, whether from pivots or volume profile, at 5-minute to daily scale, shows no entry edge after Delta Exchange India costs.

## What could not be done

- Funding is a flat assumption (A-177); real BTC funding swings by sign and size, and a daily-trend long pays the most when funding is highest.
- No BTC before August 2021 in the store, so 2021's first half (a bull top) and 2020 are missing.
- Delta's own BTC futures prices are not in the store; Binance spot stands in for them.

## Open questions

- Do open interest, funding and liquidations around levels show the stop cascades Osler describes? Price alone does not (T-4759).
- Is W4's gross drift simply daily time-series momentum? If so, test it as that, without the levels, on the full archive and other coins.
