# 236 — Which NSE stocks move 10% tomorrow, and can you buy them the day before? (2026-12-17)

**Question.** Operator, 2026-12-17: "everyday some stocks move 10-15% ... what can be
earlier signal we can get to figure out which all stock potentially move tomorrow".
They would trade at the close the day before, stocks only, on the data already held.
So: using only what is known by about 15:25 today, rank every liquid NSE stock by its
chance of closing tomorrow 10% or more above (and, separately, below) today's close.
Which behaviours carry that chance, and does buying the top of the list pay?

## Short answer

1. **Big moves are predictable as big moves.** Walk-forward over 2017-2023, the top 5
   names a day by the tree model rose 10%+ the next day 7.8% of the time, against
   a base rate of 0.66% (12x); the top 5 for a fall fell 10%+ 2.7% of the time,
   against 0.20% (14x). AUC 0.79 (up) and 0.81 (down), and between 0.74 and 0.83 in
   every single year. The model beats every one-line rule and a logistic regression.
2. **What carries it:** the size of today's move, recent volatility (high-low range),
   where today closed in its range, distance to the 52-week high, the largest daily
   gain in 20 sessions (the lottery feature), and a volume surge. Results filings,
   delivery, F&O and lists add little on top. See "Which behaviours" below.
3. **It does not make money bought at the close.** On stocks you can actually buy
   at the close (not locked at the upper band), the top 5 earn +39 bps gross a trade
   and -5 bps after delivery charges and 10 bps slippage a side; top 10 and top 20
   are worse, and 2024-2025 was worse still (-31 bps). All of the gross comes from
   tomorrow's opening gap (+60 bps), and tomorrow's session gives a third of it back
   (-20 bps).
4. **Two traps that made it look tradeable**, both now fixed and in HISTORY: picks
   locked at the upper circuit (+45 bps a trade, Sharpe 2.0, but no seller exists),
   and a lock test that missed stocks locked all day (Sharpe 4.4 that was not real).
5. **Direction is the weak part.** A stock that fell 10% today is the likeliest to
   jump 10% tomorrow (5.3%) and also to fall 10% again (5.8%). Given that a 10% move
   happens, the model calls its direction with AUC 0.69. That is real, but the
   model's picks are mostly stocks about to move a lot, either way.

## Pre-registration (written before any real-data run)

- Universe: NSE equity shares (ISIN INE...), 20-session mean traded value at least
  ₹1 crore (ADR-112), price at least ₹20. About 1,200 stocks a day.
- Labels: tomorrow's close over today's close, +10% (`up`) and -10% (`down`), two
  separate models. Corporate-action sessions dropped (A-180).
- Inputs: 48, each tagged with when it is known (`big_movers.FEATURES`): today's
  prices at 15:25 (A-181), NSE's evening files (delivery, F&O OI, trade-for-trade)
  lagged one session, results filings by their `knowledge_time` before 15:25.
- Model: `HistGradientBoostingClassifier`, settings fixed and not tuned (A-182).
  Compared with a logistic regression on within-day ranks and five one-line rules.
- Test: refit each January on every earlier year, last training session dropped;
  test years 2017-2023 (discovery). 2024-2025 to be read once, spec frozen. 2026
  never read except to rank tonight's list.
- Trade check: buy the top k by `up` probability at today's close, sell at
  tomorrow's close, ₹1 lakh each, delivery charges from `costs.model.round_trip`
  plus ₹15.93 DP, plus 10 bps slippage a side. Long only (A-183).

## Sources

Fetched 2026-12-17 (abstract pages; full texts were not read unless said).

1. Lee, S.S., "Jumps and Information Flow in Financial Markets", *Review of
   Financial Studies* 25(2), 2012, 439-479.
   https://econpapers.repec.org/RePEc:oup:rfinst:v:25:y:2012:i:2:p:439-479.
   US stock jumps follow scheduled news (earnings, analyst changes, dividend
   dates, macro releases) and the stock's own past jumps; jump sizes cluster.
   → `results_today`, `days_since_results`, `big_up_60`, `big_dn_60`, `big_any_250`.
2. Bali, Cakici and Whitelaw, "Maxing out: Stocks as lotteries and the
   cross-section of expected returns", *Journal of Financial Economics* 99(2),
   2011. https://econpapers.repec.org/RePEc:eee:jfinec:v:99:y:2011:i:2:p:427-446.
   The largest daily return in the past month predicts lower returns.
   → `max20`, `min20`. Here MAX predicts a big move tomorrow, not its sign.
3. Gervais, Kaniel and Mingelgrin, "The High-Volume Return Premium", *Journal of
   Finance* 56(3), 2001.
   https://econpapers.repec.org/RePEc:bla:jfinan:v:56:y:2001:i:3:p:877-919.
   Unusually high volume over a day or week precedes higher returns over the next
   month (visibility). → `vol_surge`, `vol_surge5`.
4. Savor, "Stock returns after major price shocks: The impact of information",
   *Journal of Financial Economics* 106(3), 2012.
   https://ideas.repec.org/a/eee/jfinec/v106y2012i3p635-659.html. Price shocks with
   news drift on; shocks without news reverse. Chan (2003), *JFE* 70(2), the same
   theme (https://econpapers.repec.org/RePEc:eee:jfinec:v:70:y:2003:i:2:p:223-260;
   only the bibliographic record was reachable). → `abs_r1`, `results_today`.
5. Parthasarathy, "Predictable patterns following large price changes and volume:
   Evidence from the Indian stock market", *Review of Behavioral Finance* 11(4),
   2019. https://www.emerald.com/rbf/article-abstract/11/4/393/367092/. Large
   one-day moves on low volume reverse in India; on high volume they continue.
   → `vol_surge` with `abs_r1`, `deliv_ratio`.
6. Gu, Kelly and Xiu, "Empirical Asset Pricing via Machine Learning", *Review of
   Financial Studies* 33(5), 2020. https://nber.org/papers/w25398. Trees and
   neural nets beat linear models through interactions; momentum, liquidity and
   volatility lead. → the tree model, and the logistic comparison.
7. Banerjee, "Price discovery after circuit breaker exhaustion: evidence from the
   National Stock Exchange of India", SSRN 6621599 (research 100; abstract only).
   After an upper-circuit day the next open overshoots by 1.86%. → `upper_lock`,
   `lower_lock`, `band_hits_60`, and the buyable rule (A-184).
8. NSE price bands of 2, 5, 10 and 20%, none for stocks with derivatives: Upstox
   help page, https://upstox.com/help-center/t-41535/ (a broker's page, not NSE's
   circular; NSE's own page redirected off nseindia.com and was not followed). → A-180.

Not found: a published model that ranks next-day 10% movers in India. The
closest work predicts jumps or crash risk in the US (Lee 2012; Karasan et al.,
arXiv 2505.16287, crash risk from firm-level sentiment).

## Data

Price panel 2015-01-01 to 2026-12-15 (raw, `price_panel.jsonl`); factor store
(`price_factors.jsonl`, 1,606 actions); delivery 2014 on; F&O futures OI
2021-07 to 2024-11 (`stock_fo_daily.jsonl`); results filings 2021-07 to 2024-12
(`nse_earnings_announcements.jsonl`); trade-for-trade lists; Nifty 50, Smallcap 100
and India VIX (`index_history.jsonl`); sectors (`sectors.json`, 1,532 ISINs;
a stock without one is compared with the market). Bulk and block deals, insider
trades, ASM/GSM and board-meeting dates were not usable: the landing files are on
B2 only, and the board-meeting file starts in October 2026. 1,547,765 eligible
stock-sessions in 2017-2023; 10,286 next-day rises of 10%+, 3,062 falls.

## Results, 2017-2023 (walk-forward, out of sample)

Hit rate = share of the top k names a day that made the move; base = share of all.

| Model | Side | AUC | Top 5 | Top 10 | Top 20 | Recall top 10 | Days with a hit, top 10 |
|---|---|---|---|---|---|---|---|
| Trees, 48 inputs | up (base 0.66%) | 0.788 | 7.8% | 5.9% | 4.4% | 9.9% | 42% |
| Trees, no results inputs | up | 0.789 | 7.7% | 5.8% | 4.3% | 9.8% | 41% |
| Logistic on day ranks | up | 0.747 | 5.7% | 4.8% | 3.9% | 8.0% | 36% |
| Rule: biggest move today | up | 0.640 | 7.0% | 5.0% | | | |
| Rule: upper circuit today | up | 0.585 | 4.3% | 3.1% | | | |
| Rule: volume surge | up | 0.619 | 3.3% | 2.9% | | | |
| Rule: 10% moves in 250 sessions | up | 0.682 | 2.2% | 2.1% | | | |
| Rule: 20-session volatility | up | 0.698 | 2.1% | 2.1% | | | |
| Trees, 48 inputs | down (base 0.20%) | 0.814 | 2.7% | 2.0% | 1.4% | 11.2% | 14% |
| Trees, no results inputs | down | 0.822 | 2.7% | 2.0% | 1.4% | 11.2% | 14% |
| Logistic on day ranks | down | 0.681 | 2.3% | 1.7% | 1.3% | 9.7% | 12% |
| Rule: biggest move today | down | 0.689 | 2.4% | 1.7% | | | |
| Rule: lower circuit today | down | 0.555 | 1.6% | 1.1% | | | |
| Rule: 20-session volatility | down | 0.726 | 1.0% | 0.8% | | | |

By year, trees, top-10 hit and AUC. Up: 2017 5.7% / 0.78, 2018 4.8% / 0.81,
2019 4.5% / 0.82, 2020 6.2% / 0.75, 2021 8.5% / 0.78, 2022 5.5% / 0.79, 2023
6.0% / 0.78. Down: 2017 1.4% / 0.78, 2018 2.0% / 0.81, 2019 4.0% / 0.83, 2020
2.4% / 0.82, 2021 0.9% / 0.79, 2022 1.8% / 0.74, 2023 1.5% / 0.79.

Given that a 10% move happens (16,503 such sessions, 75% of them up), a tree
fitted on those sessions alone calls the direction with AUC 0.69 pooled (0.63 to
0.73 a year); the fifth it rates most likely up went up 89% of the time, the
fifth it rates least likely 55%.

## Which behaviours come before a 10% move

Rates on 2017-2023 eligible sessions, next session.

| Today | Sessions | +10% next day | -10% next day |
|---|---|---|---|
| Every eligible session | 1,547,765 | 0.66% | 0.20% |
| Rose 10%+ | 11,921 | 6.20% | 1.34% |
| Fell 10%+ | 3,062 | 5.29% | 5.75% |
| Locked at the upper circuit (close = high, +4.9%+) | 14,688 | 2.17% | 0.11% |
| Locked at the lower circuit | 7,929 | 0.09% | 0.93% |
| Volume 5x its 20-session mean | 25,040 | 2.88% | 0.51% |
| 3+ moves of 10% in 60 sessions | 90,118 | 1.86% | 0.58% |
| At a 52-week high | 81,054 | 1.65% | 0.20% |
| 20%+ of its sector moved 5% | 83,157 | 1.20% | 0.36% |
| Delivery under half its mean (yesterday) | 35,378 | 0.96% | 0.34% |
| Results filed before 15:25 | 8,708 | 0.95% | 0.34% |
| Squeeze: 5-day volatility under half the 60-day | 328,049 | 0.51% | 0.09% |
| Trade-for-trade list | 27,123 | 0.04% | 0.01% |

The upper-circuit rate is lower than "rose 10%" because most locked stocks sit in
the 5% band and cannot move 10% the next day. The trade-for-trade list is almost
always in the 5% or 2% band.

**Feature groups** (`family_test`: fitted to 2021, tested 2022-2023, so the
results and F&O fields are seen; top-10 hit rate and AUC).

| Group | Up: alone | Up: full model without it | Down: alone | Down: without it |
|---|---|---|---|---|
| Full model | 5.3%, 0.785 | | 1.6%, 0.772 | |
| Today's move | 5.1%, 0.683 | 5.5%, 0.783 | 1.2%, 0.693 | 1.4%, 0.775 |
| Volatility | 4.2%, 0.717 | 5.6%, 0.782 | 1.1%, 0.732 | 1.5%, 0.767 |
| Volume, size and price | 3.6%, 0.691 | 5.5%, 0.773 | 0.8%, 0.644 | 1.5%, 0.763 |
| Trend and 52-week levels | 3.5%, 0.707 | 5.1%, 0.772 | 0.9%, 0.730 | 1.6%, 0.758 |
| Jump history and bands | 2.7%, 0.713 | 5.6%, 0.781 | 0.7%, 0.708 | 1.7%, 0.769 |
| Delivery, lists and F&O | 1.8%, 0.635 | 5.6%, 0.779 | 0.3%, 0.610 | 1.4%, 0.762 |
| Market and sector | 1.2%, 0.588 | 5.6%, 0.785 | 0.3%, 0.611 | 1.5%, 0.769 |
| Results | 0.5%, 0.515 | 5.5%, 0.786 | 0.2%, 0.542 | 1.7%, 0.796 |

No group is irreplaceable: the price groups overlap. Today's move alone gets
almost all of the up model's top-10 hit rate. Delivery, F&O, market and results
add nothing a price-and-volume model lacks. For falls, 2022-2023 hold only about
1,000 events and the "without" columns move by noise (dropping results raised the
AUC); the down model's average precision (0.008) was below "today's move" alone
(0.016), so the full down model may overfit.

## The trade check

Buy the top k by `up` probability, among stocks not closed at their high on a
rise, at today's close; sell at tomorrow's close. Net = gross − delivery charges
(≈ 24 bps incl. DP on ₹1 lakh) − 10 bps slippage a side. 2017-2023.

| k | Trades | Gross bps | Gap bps | Next-day session bps | Net bps | Median net | Win rate | Daily Sharpe |
|---|---|---|---|---|---|---|---|---|
| 5 | 8,665 | +39.0 | +60.5 | -20.1 | -4.8 | -71.5 | 40% | -0.2 |
| 10 | 17,330 | +27.7 | +58.1 | -29.2 | -16.1 | -78.8 | 40% | -1.0 |
| 20 | 34,660 | +22.9 | +55.0 | -31.0 | -20.9 | -79.0 | 40% | -1.5 |

Net by year, top 5: 2017 +24, 2018 -40, 2019 -24, 2020 -22, 2021 +9, 2022 +10,
2023 +9 bps. With the locked stocks left in (which cannot be bought), the top 5
show +45 bps net, Sharpe 2.0: that number is not achievable. A tomorrow's-return
regression on buyable stocks: top 5 -7 bps net, AUC 0.48.

## What failed, and why

- **Buying the top picks at the close.** Net about zero or negative at every k, in
  most years (table above). The gross edge is real (+30 to +40 bps) but a delivery
  round trip costs about 44 bps here (STT 0.1% a side, stamp, DP, slippage).
- **A model of tomorrow's return** (absolute-error loss, clipped at ±20%): AUC for
  `up` 0.48, top-5 net -7 bps. It learnt nothing a classifier missed.
- **Ranking by P(up) − P(down) or P(up)/(P(up)+P(down))** (first build): worse
  than P(up) alone (top 5 net -14 bps at best).
- **Results filings**: no gain in AUC (0.789 without, 0.788 with). They cover only
  2021-07 to 2024-12, and the model cannot know when a result is due.

## Decision

The model is kept as an information tool (ADR-228): `make big-movers` writes
tonight's two lists with each stock's probability, its base rate, today's move,
volume surge and count of 10% moves in a year. It is not a strategy and goes to no
gate. Nothing here was recorded in the experiment store, because no rule is
proposed; the five trade checks are written up here instead.

**Confidence.** High that big moves are predictable as big moves (seven years, each
year AUC above 0.74, beats simple rules). Medium on the cost conclusion: the
entry price is the official close plus 10 bps, not a measured 15:25 fill (A-181).

## Open questions

- A real 15:00 or 15:25 entry price for small caps would settle A-181. The operator
  chose not to fetch more minute data for now (2026-12-17).
- Results-due dates (board-meeting notices, two working days ahead) are the obvious
  missing input; the board-meeting file starts in October 2026, so this can only
  be scored forward.
- Bulk/block deals and ASM/GSM history are on B2; restoring them would add the
  deal and surveillance features the plan named.
- The 2024-2025 look: read once on 2026-12-17 with the spec frozen (models
  fitted on 2015-2023, scored on every 2024-2025 session):

  | | Base | Top 5 | Top 10 | AUC | Rule "biggest move today", top 5 |
  |---|---|---|---|---|---|
  | Up 10% | 0.62% | 9.0% (15x) | 6.6% | 0.788 (2024 0.79, 2025 0.78) | 8.4% |
  | Down 10% | 0.16% | 3.5% (22x) | 2.4% | 0.794 (2024 0.79, 2025 0.82) | 2.9% |

  The ranking held out of sample. The trade did not: buyable top 5, -31 bps a trade
  net (gross +13, gap +50, next session -37), -30 in 2024 and -32 in 2025.
