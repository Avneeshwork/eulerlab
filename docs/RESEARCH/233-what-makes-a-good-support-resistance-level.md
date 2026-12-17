# 233 — What makes a good support/resistance level on BTC, and can it be traded?

**Date:** 2026-12-17 · **Confidence:** high on the level measurements (millions of touches at 1-15 minutes, a shuffled-price null); high that nothing here pays Delta Exchange India costs

**Result first.** Levels are real but not profitable. Swing pivots, window extremes and kernel extremes on 1- to 15-minute BTC closes are respected 4 to 8 points more often than the same levels drawn on shuffled prices, and more so with each prior bounce (Garzarelli et al. 2014; Chung and Bellotti 2021). But the bounces are small and the breaks are large. From 5 minutes up, a trade that fades the level does *worse* than on shuffled prices. Round numbers and the prior day's high, low and open break *more* often than chance on the first touch, as Osler's stop-loss cascades predict. No method's bounce or break move reaches the ~14 bp Delta round trip. Added to a walk-forward model, S/R features did not raise its out-of-sample correlation (H-0363 FAIL).

## Question

Operator, 2026-12-17, after ten traded S/R rules failed (research 231, 232): "research on how to make good support and resistance and then backtest". The plan approved with "go": measure level quality first, keep only methods whose move beats Delta costs, then backtest those, or test S/R as model features if none does.

## Sources (fetched 2026-12-17)

- Garzarelli, F., Cristelli, M., Zaccaria, A. and Pietronero, L. (2014), *Memory effects in stock price dynamics: evidences of technical trading*, Sci. Rep. 4, 4487; arXiv:1110.5197 (read the ar5iv HTML). https://ar5iv.arxiv.org/html/1110.5197. LSE tick data 2002. A bounce is entering a stripe of width δ (mean price change at that scale) and leaving on the same side. Memory is significant at 45, 60 and 90 s; **not at 180 s** (p 0.08 and 0.32). Bounce odds rise with prior bounces; shuffled returns give about 0.5.
- Chung, K. and Bellotti, A. (2021), *Evidence and Behaviour of Support and Resistance Levels in Financial Time Series*, arXiv:2101.07410 (PDF). https://web3.arxiv.org/pdf/2101.07410. Levels are rolling 60/240-minute window extremes, with zone gamma = mean absolute price change. Minute data 2018 (EURUSD, LLOY, Brent). Bounce odds beat shuffled returns (most permutation Λ > 0.95) and rise with b_prev. They fade to 0.5 after about 350 min (one prior bounce, EURUSD) to 900 min (four).
- Tsinaslanidis, P. (2024), *Testing Horizontal Support and Resistance Zones on Cryptocurrencies*, Springer Proc. Business and Economics, pp. 1073-1084. https://ideas.repec.org/h/spr/prbchp/978-3-031-49105-4_62.html (abstract only). Daily BTC, ETH and BNB 2018-2022: support bounces more than resistance. Two of three bounce strategies beat buy-and-hold risk-adjusted, for one coin only.
- Chan, J. Y.-L., Phoong, S. W., Cheng, W. K. and Chen, Y.-L. (2022), *Support Resistance Levels towards Profitability in Intelligent Algorithmic Trading Models*, Mathematics 10(20) 3888. https://ideas.repec.org/a/gam/jmathe/v10y2022i20p3888-d947666.html (abstract only). S/R features raised an FX model's aggregate profit by 65% over eight pairs.
- Tengelin, K. and Sopasakis, A. (2020), *Tick based clustering methodologies establishing support and resistance levels in the currency exchange market*, National Accounting Review 2(4). http://www.aimspress.com/article/10.3934/NAR.2020021 (abstract only). K-means and Gaussian-mixture clustering of EURUSD ticks.
- Lo, Mamaysky and Wang (2000), Osler (2001, 2003, 2005) and Urquhart (2017): see research 231.

**Not found or not readable:** the full texts of Tsinaslanidis (2024), Chan et al. (2022) and Tengelin and Sopasakis (2020), which were paywalled or blocked. A ResearchGate preprint on stochastic and volume-weighted S/R zones could not be fetched. No study measures S/R on crypto below the daily scale.

## Method

`strategies/studies/crypto_sr_quality.py` (`make crypto-sr-quality`), `strategies/studies/crypto_sr_features.py` (`make crypto-sr-features`). Data: BTCUSDT 1-minute bars from the store, 2021-08-01 to 2026-12-14. The level lab reads discovery only (2021-10-01 to 2025-12-14).

- **Seven level methods**, each run on closes sampled every 1, 5, 15 and 60 minutes (28 cells), all causal: M1 window extreme (lowest/highest of 60 bars before and 3 after, Chung-Bellotti); M2 swing pivot (3 bars each side); M3 kernel extreme (Gaussian smooth, sigma 3 bars, LMW 2000); M4 volume-at-price nodes; M5 multiples of 1,000 USD; M6 prior UTC day high, low and open and prior week high and low; M7 time-at-price nodes.
- **Zone** = level ± w, w = mean absolute change per bar over the previous day (Chung-Bellotti's gamma): 4.2 bps at 1m, 9.5 at 5m, 16.3 at 15m, 32 at 60m (medians). A level lives a day (a week at 60m) or until broken.
- **Null:** the same methods on the same minutes with 1-minute returns shuffled within each UTC day (seed 233), which keeps each day's move and volatility and removes memory.
- **Measures:** p(bounce | b_prev); the "zone trade" (enter at the zone entry in the bounce direction, exit where price leaves the zone); the move 15/60/240 minutes after a break, in the break direction.

## Findings: level quality (discovery, 2021-10 to 2025-12)

Columns: exits counted; p(bounce) on the first touch and after 3+ bounces, real / shuffled; the zone trade after one prior bounce, in bps, real / shuffled; the move 240 minutes after a break, in bps, real / shuffled.

| Method | Scale | Exits | p first touch | p after 3+ | Zone trade (b_prev 1) | After break, 4 h |
|---|---|---|---|---|---|---|
| M1 window extreme | 1m | 189,542 | 0.542 / 0.495 | 0.603 / 0.534 | −2.7 / −3.2 | −0.6 / −0.6 |
| M2 swing pivot | 1m | 936,543 | 0.546 / 0.497 | 0.605 / 0.531 | −2.2 / −3.2 | −1.0 / −0.4 |
| M3 kernel extreme | 1m | 332,488 | 0.540 / 0.492 | 0.610 / 0.531 | −2.5 / −3.2 | −1.1 / −0.6 |
| M4 volume node | 1m | 393,177 | 0.493 / 0.482 | 0.607 / 0.536 | −2.8 / −2.8 | −2.1 / +0.1 |
| M5 round 1000 | 1m | 5,012 | 0.375 / 0.465 | 0.548 / 0.514 | −5.5 / −3.6 | −2.1 / −0.1 |
| M6 prior day/week | 1m | 3,889 | 0.388 / 0.463 | 0.562 / 0.566 | −7.6 / −4.2 | +0.0 / +3.1 |
| M7 time node | 1m | 373,133 | 0.491 / 0.480 | 0.606 / 0.539 | −2.8 / −2.9 | −2.5 / +0.5 |
| M2 swing pivot | 5m | 187,256 | 0.576 / 0.536 | 0.631 / 0.568 | −4.8 / −4.2 | −2.1 / −0.5 |
| M3 kernel extreme | 5m | 62,863 | 0.574 / 0.534 | 0.639 / 0.574 | −5.7 / −4.1 | −2.5 / −1.4 |
| M5 round 1000 | 5m | 5,081 | 0.420 / 0.513 | 0.582 / 0.575 | −8.1 / −6.0 | −2.1 / −0.2 |
| M6 prior day/week | 5m | 4,223 | 0.438 / 0.531 | 0.627 / 0.595 | −10.6 / −4.3 | −0.3 / +3.2 |
| M2 swing pivot | 15m | 55,740 | 0.589 / 0.541 | 0.649 / 0.583 | −8.0 / −5.7 | −1.4 / −0.8 |
| M7 time node | 15m | 16,970 | 0.551 / 0.537 | 0.645 / 0.584 | −7.0 / −6.3 | −2.8 / +1.2 |
| M2 swing pivot | 60m | 14,836 | 0.563 / 0.544 | 0.624 / 0.586 | −19.2 / −9.7 | +1.7 / −1.6 |
| M4 volume node | 60m | 5,278 | 0.506 / 0.538 | 0.585 / 0.591 | −22.8 / −7.5 | +5.0 / −4.8 |
| M7 time node | 60m | 5,174 | 0.514 / 0.531 | 0.572 / 0.600 | −22.4 / −5.3 | +6.0 / −3.3 |

All 28 cells are in `logs/crypto-sr-quality/quality.json` (the run's output; the table shows the informative ones).

1. **Price-path levels have memory, as the papers say.** At 1 to 15 minutes, M1, M2 and M3 are bounced 4 to 5 points more often than on shuffled prices at the first touch, and 6 to 8 points more after three bounces. The more a level has held, the likelier it holds again. Garzarelli's and Chung-Bellotti's result holds on BTC.
2. **The memory fades with scale.** At 60 minutes the excess is 2 points or less, and M3 falls below the null. This matches Garzarelli's loss of significance at 180 s, and it is why research 231 and 232 found nothing at 5m to daily.
3. **Volume and time nodes only matter after they have held.** On the first touch they are no better than chance. After three bounces they are 5 to 7 points better.
4. **Round numbers and prior-day levels break more than chance on the first touch,** by 6 to 9 points (M5 at 1m: 0.375 vs 0.465). That is Osler's stop-loss clustering just past those prices. Those breaks are not followed by a move worth trading (−2 to +0 bps at 4 h).
5. **Fading pays less than nothing, and the gap widens with scale.** The zone trade is negative on real and shuffled prices alike, because a break overshoots further than a bounce. From 5 minutes up it is worse on real prices than shuffled. At 60 minutes the real zone trade loses about 20 bps against 8 to 10 shuffled. Levels hold more often, but when they go they go hard (Osler 2005: stop-loss orders move price more, and for longer, than take-profits).
6. **The only edge over the null in bps is at 1 minute, about 1 bp a touch** (M2: −2.2 vs −3.2). The best break continuation is +5 to +6 bps at 4 h after 60-minute node breaks, against −3 to −5 shuffled. All of these are well under the ~14 bp Delta taker round trip, and under the ~5 bp maker one. By the plan's step 3, no method goes to a stand-alone backtest.

## Findings: S/R as model features (H-0363, step 5)

A ridge forecast of the next 4 hours at every 1h close, refit monthly on an expanding window, first forecast April 2022. Baseline: 1h/4h/24h returns, 24h volatility, hour of day. Plus S/R: 22 features from M2 at 15m and 60m and M7 at 60m (distance in zone widths, bounce count and age of the nearest level above and below, breaks in the last hour), and distance to the nearest 1,000 USD.

| | Months | Mean monthly IC | Trades (Delta taker) | Net bps (t) | Total |
|---|---|---|---|---|---|
| Discovery baseline | 45 | −0.011 | 103 | −15.9 (−0.9) | −16% |
| Discovery + S/R | 45 | −0.010 | 623 | −21.4 (−3.9) | −75% |
| Check year baseline | 13 | +0.032 | 0 | — | — |
| Check year + S/R | 13 | −0.024 | 10 | +2.9 (0.0) | −0.1% |

S/R features moved the IC by +0.0016 (paired t 0.16) in discovery and by −0.056 (paired t −3.2) in the check year. The model trades more with them and loses more. H-0363 fails both conditions. The trade threshold was the full Delta round trip plus 4h of funding (14.3 bps), not the 12.8 bps written on the card; the card's sum left out slippage.

## Decision

Nothing is gated, papered or traded. In the research ledger: price-based S/R on BTC is a real but small effect, concentrated under 15 minutes. It is too small to pay any taker fee, and it does not help a 4-hour forecast.

What would change this: costs near zero, meaning maker-only fills with rebates, which Delta's schedule does not offer at our size. Or data that sees the orders behind levels (order-book depth, liquidation clusters), which the store does not hold (T-4759).

## What could not be done

- No order book, so "levels" are inferred from trades only; the papers' tick-level scales (45-90 s) are below the store's 1-minute bars.
- One null draw (seed 233). The real-minus-null gaps on hundreds of thousands of touches are far larger than a single shuffle's noise, but no permutation p-values were computed.
- Three full papers unread (paywalled or blocked).

## Open questions

- Does the 1-minute memory pay as a maker-only market-making signal (quotes at levels)? That needs order-book data and a queue model.
- Is the first-touch break excess at round numbers stronger on the other four coins?
