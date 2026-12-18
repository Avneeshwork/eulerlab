# 231 — BTC intraday support and resistance: five rules on 1h, 15m and 5m

**Date:** 2026-12-17 · **Confidence:** high that these five rules lose after costs on this year; low on anything wider (one coin, one year, a 48% fall)

**Result first: all five rules FAIL.** Gross of costs each makes between −3.8 and +2.7 bps a trade. A Binance spot round trip costs about 22 bps. Net of spot costs every rule loses 20 to 26 bps a trade and 81% to 93% of capital over the year. At futures fees (0.05% taker) they still lose 10 to 16 bps a trade. None beats its own exits from random entry times by a margin that matters.

## Question

The operator (2026-12-17): run intraday crypto rules on minute bars, built on support and resistance across 1h, 15m and 5m, backtest the last year, model take-profit and stop-loss from published work, and bring five good strategies. Then: "let's first do for btc only".

## Sources (fetched 2026-12-17)

S/R detection and why levels might matter:
- Osler, C. L. (2001), *Currency Orders and Exchange-Rate Dynamics: Explaining the Success of Technical Analysis*, NY Fed Staff Report 125 (published J. Finance 58(5), 2003). https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr125.html. Stop-loss and take-profit orders at a large FX bank cluster at round numbers; take-profits explain reversals at S/R, stop-losses the acceleration through it.
- Osler, C. L. (2002), *Stop-Loss Orders and Price Cascades in Currency Markets*, NY Fed Staff Report 150 (J. Int. Money and Finance 24(2), 2005). https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr150.html. Trends are faster after rates reach round numbers where stops cluster; effects last hours, not days.
- Chung, K. and Bellotti, A. (2021), *Evidence and Behaviour of Support and Resistance Levels in Financial Time Series*, arXiv:2101.07410. https://arxiv.org/abs/2101.07410v1. Intraday S/R reverses trends at a significant rate; more prior bounces raise bounce odds; odds decay with time.
- Garzarelli, F., Cristelli, M., Zaccaria, A. and Pietronero, L. (2011/2014), *Memory effects in stock price dynamics: evidences of technical trading*, arXiv:1110.5197 (Sci. Rep. 4, 4487). https://www.arxiv.org/abs/1110.5197. Prices bounce on S/R more than they cross.
- Brock, W., Lakonishok, J. and LeBaron, B. (1992), *Simple Technical Trading Rules and the Stochastic Properties of Stock Returns*, J. Finance 47(5). https://ideas.repec.org/a/bla/jfinan/v47y1992i5p1731-64.html. Trading-range breaks predict returns on daily Dow data.
- Lo, A., Mamaysky, H. and Wang, J. (2000), *Foundations of Technical Analysis*, NBER w7613 / J. Finance 55(4). https://www.nber.org/papers/w7613. Automatic extrema detection (kernel regression); patterns carry some information.
- Urquhart, A. (2017), *Price clustering in Bitcoin*, Economics Letters 159. https://ideas.repec.org/a/eee/ecolet/v159y2017icp145-148.html. Bitcoin prices cluster at round numbers; **no significant return pattern after them**.
- De Nicola, G. (2021), *On the Intraday Behavior of Bitcoin*, Ledger 6. https://ledger.pitt.edu/ojs/ledger/article/view/213. Negative 1-4 h autocorrelation (mean reversion).
- Shen, D., Urquhart, A. and Wang, P. (2022), *Bitcoin intraday time series momentum*, Financial Review 57(2). https://research.birmingham.ac.uk/en/publications/bitcoin-intraday-time-series-momentum/.

Take-profit and stop-loss models:
- Kaminski, K. and Lo, A. (2008/2014), *When Do Stop-Loss Rules Stop Losses?*, J. Financial Markets 18. https://ideas.repec.org/p/hhs/sifrwp/0063.html. Under a random walk a stop always lowers expected return; it adds value only with momentum.
- Carr, P. and López de Prado, M. (2014), *Determining Optimal Trading Rules Without Backtesting*, arXiv:1408.1159. https://www.arxiv.org/pdf/1408.1159. Fit an O-U process, simulate a grid of profit-take and stop pairs, choose by Sharpe; the optimum blurs as the process nears a random walk.
- López de Prado, M. (2018), *Advances in Financial Machine Learning*, ch. 3 (triple-barrier labels). Book; not fetched. Used for S3's barrier form only.
- Zarattini, C., Barbon, A. and Aziz, A. (2024), *A Profitable Day Trading Strategy For The U.S. Equity Market*. https://www.alexandria.unisg.ch/server/api/core/bitstreams/3c2989c4-688d-4d78-8a71-f02690990d51/content. Stop at 10% of ATR(14), close at the session end; equities, not crypto.
- Wilder's ATR (1978, book) and the chandelier trailing stop are practitioner conventions; no paper validates the multiple.

Costs:
- Binance support FAQ (en-IN): regular-user example fee 0.1%; 25% off with BNB. https://www.binance.com/en-IN/support/faq/detail/e85d6e703b874674840122196b89780a
- Binance futures fee FAQ (updated 2026-05-01): 0.02% maker, 0.05% taker, called "hypothetical" example rates. https://www.binance.com/support/faq/360033544231

**Not found:** no peer-reviewed test of multi-timeframe S/R entries on crypto minute data, and none that reports results net of exchange fees. The S/R papers are on equities and FX. Osler's order data are one FX bank in the 1990s.

## Method

`src/eulerlab/intraday/crypto_sr.py` (levels, fills, costs) and `src/eulerlab/strategies/studies/crypto_sr_five.py` (the five rules). `make crypto-sr CSV=...`.

- **Data:** BTCUSDT 1-minute bars from the repo's crypto archive (B2, Binance's public dumps), 2025-11-01 to 2026-12-14 UTC: 588,960 bars, no minute missing. Exported on the operator's Mac by `crypto_store.fetch`. Signals in the last 365 days, 2025-12-15 to 2026-12-14; the 44 days before warm up the levels, ATR and the S5 fit. BTC went from 88,172 to 45,821 over the year (−48%).
- **Levels:** swing highs and lows with 3 bars each side on 1h and 15m bars, known only 3 bars later. A pivot within 0.5 ATR(14) of a live level is a new touch of it. Levels expire 14 days (1h) or 3 days (15m) after the last touch. Rules use levels with 2+ touches.
- **Fills:** a signal at a 5-minute close fills at the next minute's open. Exits are checked minute by minute, the stop first when one minute touches both. A gap through a stop fills at the open. One position at a time per rule. A trade with a stop under 0.25% away or a fixed target under 0.40% away is skipped.
- **Costs per side:** spot 0.10% fee plus 1 bp slippage (2 bps on stops), about 22 bps a round trip; futures 0.05%; and spot at 2x. Indian crypto tax (A-006) not included.
- **Controls:** (1) every rule's trades replayed from random 5-minute closes with the same side, stop, target and holding time (seed 231); (2) an event study of every signal, overlapping ones included: the side-signed return from the next open at 15 min to 24 h, gross.
- Pre-registered as H-0353 to H-0357 and committed before the first run. One pass, nothing tuned: 5 configurations screened. A screen, not a gate entry; the ledger is unchanged.

## Findings

| Rule | Trades | Longs | Win (gross) | Gross bps | Random entry, same exits, gross | Futures net | Spot net (t) | Spot total | Max DD | Spot Sharpe | Halves (spot bps) | 2x spot |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 zone bounce (H-0353) | 612 | 336 | 32% | −3.8 | +8.7 | −16.4 | −26.4 (−6.9) | −81% | −82% | −6.77 | −22.5 / −30.4 | −49.1 |
| S2 breakout retest (H-0354) | 919 | 445 | 34% | +0.7 | +6.2 | −12.3 | −22.3 (−7.6) | −88% | −88% | −6.51 | −22.2 / −22.4 | −45.3 |
| S3 liquidity sweep (H-0355) | 1,176 | 599 | 25% | +0.7 | −1.5 | −12.0 | −22.0 (−9.2) | −93% | −94% | −7.85 | −23.9 / −19.8 | −44.7 |
| S4 round-number cascade (H-0356) | 925 | 432 | 44% | −0.8 | +1.9 | −13.2 | −23.2 (−10.2) | −89% | −89% | −11.53 | −26.8 / −18.7 | −45.6 |
| S5 trend pullback, OTR exits (H-0357) | 1,059 | 530 | 64% | +2.7 | −1.2 | −9.6 | −19.6 (−5.6) | −88% | −89% | −5.55 | −17.1 / −22.7 | −41.9 |

Per-trade returns compound at 1x, so "Spot total" is what one account would have lost. Every quarter of every rule is negative net of spot costs.

1. **The entries carry no usable information at trading horizons.** Event study, side-signed gross bps: S1 −1.0 (15 min), −0.7 (1 h), +2.4 (4 h); S2 +1.5, +2.0, −0.7; S3 −0.4, −0.3, −0.4 over 5,888 signals; S4 −1.4, −1.7, −6.9. All |t| < 2. A 22 bp round trip needs roughly ten times these moves.
2. **Bounces at well-touched 1h levels did worse than random entries with the same exits** (S1 −3.8 vs +8.7 bps gross). On BTC this year, the Chung-Bellotti bounce effect did not show up in a tradeable form.
3. **Round-number breaks reversed rather than cascaded.** S4 signals lose 6.9 bps at 4 h and 10.9 at 12 h (t −1.7, −1.8). That fits Urquhart's "no pattern after round numbers" and Osler's take-profit reversals better than her stop-loss cascades. It is too weak to trade the other way after costs.
4. **The O-U fit says BTC is close to a random walk.** The deviation from the 1h EMA has phi = 0.9963 per 5 minutes, a half-life of about 16 hours. The optimal-rule grid's best simulated Sharpe was **negative** on both sides after costs (−0.44 long, −0.25 short), so the model itself said not to trade. The chosen stop (10 sigma, 1.6%) sits on the grid's edge. This is the failure Carr and López de Prado warn about.
5. **S5's 12-24 h signal drift (+11.5 bps at 12 h) is the bear market, not a level effect.** The signals overlap heavily (25,600 signals, mostly the same moves), so its t of 10.9 is inflated many times over. In a year BTC fell 48%, trend-side shorts collect the drift. S5 at random times with the same exits made −1.2 bps gross.
6. **At Delta Exchange India costs** (0.059% taker with GST, research 232) the five lose 12.3 to 18.9 bps a trade (S5 to S1).
7. **Costs are the whole story at this frequency.** Gross results sit between −4 and +3 bps a trade; costs are 11 to 22 bps. Even maker-only futures fees (0.02% a side) would leave S5 at about −2 bps.

## Decision

All five are dead as written (no tuning and resubmitting, CLAUDE.md). Hypotheses marked `rejected`. Nothing goes to the gate or to paper.

What the numbers point to for any second round, which would need new pre-registered cards:
- **Hold longer, so gross moves outgrow costs:** levels on 4h and daily, entries on 1h, holds of days.
- **Add data that sees the stops Osler describes:** futures liquidations, open interest and funding around levels, not price alone.
- **Cut cost per trade:** resting limit orders at the level (maker), futures rather than spot.

## What could not be done

- One coin and one year, falling almost the whole time; no other regime was tested (the operator asked for BTC first).
- Order-book spread and depth are not in the archive; 1 bp of slippage on BTCUSDT is assumed (A-186).
- No holdout: the operator asked for the last year, which is also the agent fund's forward-test year (ADR-230).
- López de Prado (2018) and Wilder (1978) are books and were not fetched.

## Open questions

- Do the same rules on ETH, SOL, BNB and XRP (exported, not yet run) say the same?
- Does a 4h/daily-level version clear costs over 2021-2026 on the full archive?
