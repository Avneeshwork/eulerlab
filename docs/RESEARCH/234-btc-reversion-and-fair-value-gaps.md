# 234 — BTC mean reversion and fair value gaps, check year first

**Date:** 2026-12-17 · **Confidence:** high that five of six lose; low on R3 (27 and 196 trades)

**Result first: all six cards fail.** Five lose money in the last year at Delta Exchange India costs. One, R3 (fade a 5-minute liquidation flush), made +6.3 bps a trade on 27 trades in that year. On 2021-2025 it made +12.3 bps gross but −1.9 bps after Delta taker costs (196 trades), so it fails the discovery bar too. R3's entry is the only signal in four rounds whose gross move clearly beats random entries in both periods.

## Question

Operator, 2026-12-17: "let's work on some reversion strategy or fair value gap strategy". The plan was approved with "go first test last 1 year for all only for positive ones test long".

## Sources (fetched 2026-12-17)

- De Nicola, G. (2021), *On the Intraday Behavior of Bitcoin*, Ledger 6. https://ledger.pitt.edu/ojs/ledger/article/view/213 and https://epub.ub.uni-muenchen.de/97651/. Negative 1, 2 and 4 h autocorrelation; larger moves revert more; the author links this to overreaction and cascading liquidations.
- Caporale, G. M., Plastun, A. and Oliinyk, V. (2019), *Bitcoin fluctuations and the frequency of price overreactions*, Financial Markets and Portfolio Management 33(2). https://ideas.repec.org/a/kap/fmktpm/v33y2019i2d10.1007_s11408-019-00332-5.html (abstract only). How often BTC overreacts helps predict its price.
- FXNX (broker blog), *Fair Value Gap Fill Rate: Measured Across Thousands of Gaps*. https://fxnx.com/en/blog/fair-value-gap-fill-rate-measured-across-thousands-gaps. Not academic. About 75% of gaps are tapped and 49% fully filled on FX, indices and gold; no returns reported.
- Osler (2005) on stop-loss cascades: research 231.

**Not found:** any academic study of fair value gaps. Caporale and Plastun's overreaction papers on Brunel's site and Emerald could not be fetched (bot walls).

## Method

`strategies/studies/crypto_reversion.py`, `make crypto-reversion CSV="old new"`. BTCUSDT 1-minute bars, 2021-08 to 2026-12-14. Fills at the next minute's open, exits minute by minute with the stop first, 1x, one position at a time. Costs: Delta taker 0.059% a side plus slippage and funding (A-177). The six cards (H-0364 to H-0369) were committed before the run. Step 1 runs all six on 2025-12-15 to 2026-12-14. Step 2 runs 2021-10-01 to 2025-12-14 only for cards net positive at Delta taker in step 1.

## Findings

Step 1, last year (BTC −49%):

| Card | Trades | Win | Gross bps | Random-entry gross | Delta maker | Delta taker (t) | Year | Max DD |
|---|---|---|---|---|---|---|---|---|
| R1 big-move fade (H-0364) | 156 | 48% | −0.5 | +3.7 | −5.9 | −14.9 (−1.0) | −23% | −32% |
| R2 VWAP stretch (H-0365) | 168 | 18% | −10.5 | −2.5 | −17.3 | −25.5 (−2.8) | −36% | −40% |
| R3 liquidation flush (H-0366) | 27 | 67% | +20.5 | −37.6 | +15.1 | **+6.3** (0.2) | +1% | −7% |
| R4a FVG continuation (H-0367) | 850 | 35% | +1.8 | −0.3 | −4.8 | −13.2 (−3.8) | −69% | −69% |
| R4b FVG fill (H-0368) | 1,131 | 40% | −5.6 | +2.4 | −11.8 | −20.3 (−9.1) | −90% | −90% |
| R5 RSI(2) in the daily trend (H-0369) | 258 | 55% | −15.4 | −0.3 | −21.8 | −30.5 (−4.2) | −55% | −56% |

Step 2, 2021-10 to 2025-12, R3 only: 196 trades, 63% win, gross **+12.3** bps (random entries with the same exits: −2.9), Delta maker +6.9, **Delta taker −1.9** (t −0.2), 2x costs −16.2. Halves −5 / +6. By year: 2021 −32, 2022 −5, 2023 +19, 2024 +5, 2025 +2. Bar: fails net positive, both halves and 2x costs; passes 3 of 5 years and beats random.

1. **Fair value gaps carry nothing.** Over 2,200 gap retests, the move in the gap's direction is +0.5 to +2.2 bps at 1 to 24 h (t under 1.2). Over 3,100 new gaps, the fade is −1.7 to +0.5. Gaps are neither filled nor respected more than chance would give, and both readings lose about the cost of a round trip.
2. **Price stretches do not revert in a falling year.** R2 lost 93 bps at 12 h after its signals (t −5.4): 2.5-sd deviations from the VWAP kept going. R5's RSI(2) dips reverted by 9 bps at 12 h, less than costs.
3. **3-sigma hourly moves do not reliably revert** (R1: −5 bps at 1 h, +9 at 4 h, t under 0.7). De Nicola's negative autocorrelation is a small average effect, not a tradeable one after Delta costs.
4. **Liquidation flushes do revert.** R3's signals moved back +57 bps at 1 h and +60 at 4 h in the last year (27 signals, t 1.5 and 1.1), and +18 and +31 bps on 2021-2025 (201 signals, t 1.2 and 1.8). The card's 50% retrace target caps each trade at about half the bar's move, which leaves +12 bps gross over four years, under the 14 bp taker round trip. This is the one entry in four rounds of research (231 to 234) that beats random entries in both periods.

## Decision

All six rejected as written; no tuning. R3's entry may be worth a new pre-registered card that holds the reversion longer (a time exit at 4 h, which the event study favours). Its results here were seen first, so such a card would need the other four coins or forward paper trading as its test, not this BTC history.

## What could not be done

- Liquidation data itself: R3 infers a flush from a 1.5%, 5x-volume bar. Binance's liquidation stream is not in the store (T-4759).
- Maker fills: fading a flush with resting limit orders would pay the 0.0236% maker rate, where R3 nets +6.9 bps on 2021-2025. Whether such orders fill without adverse selection cannot be told from 1-minute bars.
