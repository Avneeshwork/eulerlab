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
   are worse. All of the gross comes from tomorrow's opening gap (+60 bps), and
   tomorrow's session gives a third of it back (-20 bps).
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
stock-sessions in 2017-2023; 10,268 next-day rises of 10%+, 3,095 falls.

## Results, 2017-2023 (walk-forward, out of sample)

RESULTS_TABLES

## Which behaviours come before a 10% move

LIFT_TABLE

FAMILY_TABLE

## The trade check

TRADE_TABLE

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
- The 2024-2025 look: SELECTION_RESULT
