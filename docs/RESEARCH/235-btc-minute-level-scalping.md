# 235 — BTC minute-level scalping, check year first

**Date:** 2026-12-17 · **Confidence:** high that none of the five pays at Delta costs; low on C5's forward drift (325 signals, one year)

**Result first: all five scalp cards fail, and so do their 1 h and 4 h hold versions.** Every card loses money in the last year at its pre-registered cost, so none reached the 2021-2025 step. Four of the five have no gross edge at all (−1.9 to +0.8 bps a trade). C5, following a big first five minutes of a UTC hour, is the only entry with a forward drift: +7.7 bps after 1 hour (t 1.9) and +15.6 bps after 4 hours (t 2.4). As traded it made +8.2 bps gross but −6.0 bps after Delta taker costs.

## Question

Operator, 2026-12-17: "research on some scalping strategy of minute level". The plan was approved with "go if nothing work we will test 1,4hr trades".

## Sources (fetched 2026-12-17)

- Kim, J. and Hansen, P. (2026), *The Quarter-Hour Effect*, arXiv:2607.09426. https://arxiv.org/abs/2607.09426. Binance perpetuals, 2021-2024. Returns in the first seconds after each quarter-hour mark are predictable (AUC about 0.60), but the edge is about 0.5 bp, a tenth of a 5 bp taker fee. The authors show no strategy that pays after fees. Order imbalance at the marks predicts returns over the next 4-12 hours.
- Albers, J., Cucuringu, M., Howison, S. and Shestopaloff, A. (2025), *The Market Maker's Dilemma*, arXiv:2502.18625. https://arxiv.org/abs/2502.18625. A live experiment with resting orders on Binance's BTC perpetual: the more likely an order is to fill, the worse the price moves after the fill (adverse selection). Most textbook maker rules lose even at a rebate; the ones that worked traded against order-book imbalance.
- Cestari, R. et al. (2023), arXiv:2312.16190. https://arxiv.org/abs/2312.16190. A Hawkes / order-book imbalance forecast of the next crypto price move; no transaction costs.
- Osler (2005) on stop-loss cascades: research 231. De Nicola (2021) on intraday reversal: research 234.

**Not found:** any peer-reviewed or working-paper study showing a net-positive minute-level BTC strategy for a taker at retail fees. arXiv 1704.08175 (jumps in Bitcoin) and an Imperial College thesis on crypto forecasting turned up in search but were not read.

## How big BTC's minute moves are (measured, last year)

| Horizon | Median absolute move | Share above 14 bps (Delta taker round trip) |
|---|---|---|
| 1 min | 2.5 bps | 4.3% |
| 5 min | 5.8 bps | 19.7% |
| 15 min | 10.0 bps | 37.9% |
| 60 min | 20 bps | 62% |

The median 1-minute high-low range is 4.5 bps. A taker scalp must call direction and also catch one of the rare moves that clear the fee.

## Method

`strategies/studies/crypto_scalp.py`, `make crypto-scalp CSV="old new"`. BTCUSDT 1-minute bars, 2021-08 to 2026-12-14. Taker cards fill at the next minute's open. C4 rests a limit order at the signal close for 3 minutes and fills only when a later minute trades strictly through it; in the fill minute only the stop can trigger. Exits are walked minute by minute, stop first; 1x, one position at a time. Costs: Delta taker 0.059% a side plus slippage and funding (A-177); C4's primary cost is maker in, taker out (0.0413% a side on average). The cards (H-0370 to H-0374) were committed before the first run. Step 1: last 365 days. Step 2 (2021-2025): only cards net positive in step 1. Step 3 (operator's fallback): the same entries held 1 h and 4 h, stop 1.5 x the 1h ATR, no target, through the same steps. Re-runs are byte-identical.

## Findings

Step 1, 2025-12-15 to 2026-12-14, scalp exits:

| Card | Signals | Trades | Win | Gross bps | Random-entry gross | All maker | Primary cost (t) |
|---|---|---|---|---|---|---|---|
| C1 1m spike fade (H-0370) | 923 | 814 | 40% | −0.9 | −0.9 | −6.3 | −15.1 (−10.6) |
| C2 1m range expansion (H-0371) | 3,272 | 1,814 | 28% | +0.5 | +0.2 | −5.1 | −13.8 (−14.7) |
| C3 quarter-hour first minute (H-0372) | 2,505 | 1,947 | 23% | +0.8 | +0.1 | −4.9 | −13.5 (−17.8) |
| C4 maker micro-reversion (H-0373) | 3,333 | 2,575 filled | 38% | −1.9 | −0.4 | −6.8 | −11.3 (−16.7) |
| C5 hour-open momentum (H-0374) | 325 | 322 | 40% | +8.2 | +0.8 | +2.8 | −6.0 (−1.7) |

Side-signed forward move of every signal, gross bps (t):

| Card | 1 min | 5 min | 15 min | 60 min | 240 min |
|---|---|---|---|---|---|
| C1 | +0.2 | −1.9 | −2.9 (−1.6) | −4.0 (−1.6) | −4.3 |
| C2 | −0.3 | −0.5 | −0.7 | −0.8 | −3.4 (−2.1) |
| C3 | +0.3 (1.0) | −0.6 | −0.3 | −0.5 | +2.0 |
| C4 | −0.1 | +0.2 | −0.4 | +0.1 | +0.2 |
| C5 | −0.2 | +1.6 | +4.4 (2.0) | +7.7 (1.9) | +15.6 (2.4) |

Step 3, 1 h and 4 h holds, primary cost bps a trade: C1 −19.6 / −20.4, C2 −14.7 / −17.6, C3 −14.6 / −10.6, C4 −14.9 / −17.8, C5 −9.3 / −10.1. None positive; step 2 never ran.

What this shows:

1. **One-minute spikes do not revert within 15 minutes.** C1 fades a 5-sigma minute on 5x volume; the move keeps going slightly (−2.9 bps at 15 min). The 5-minute flush in research 234 reverted; a single minute does not.
2. **Big one-minute bars do not continue either.** C2 and C3 have no drift at any horizon. The quarter-hour effect, if it is there, lives inside the first seconds, below what 1-minute bars can see.
3. **Maker fills are adversely selected, as Albers et al. found.** C4's filled orders earn −1.9 bps gross, worse than the same exits from random times (−0.4). Even at maker fees on both sides it loses 6.8 bps a trade.
4. **C5's hour-open move carries on for hours, but is too small and too rare.** 325 signals a year, +15.6 bps at 4 hours. That is about the 14 bp round trip, and the stop at the 5-minute range cuts it further.

## Decision

All five cards rejected. No minute-level scalp on BTC is worth building on OHLCV data at Delta's retail fees. C5's drift is a lead, not a result: it is the 22nd BTC card tested today, from one year, and did not pass its own bar. Any follow-up is a new pre-registered card on other coins or forward paper, not a re-tune on BTC (T-4767).

## Open questions

- Would order-book or signed-trade data (T-4763) show an edge that OHLCV hides? The papers say yes for seconds, and say it does not survive fees.
- Delta's real maker fill rate and queue position are unknown; C4's trade-through rule is an approximation in both directions.
