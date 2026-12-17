# 230 — PCA residuals, a neural net and a top-tenth classifier on the top 250 stocks, tested on Dec 2021 to Dec 2026 (2026-12-17)

**Question.** Research 229's boosted trees lost to the linear book. Its top
picks earned the least, even though its ranking of the whole cross-section
was the best. This note tries three other model families and their average.
It runs on a smaller, liquid universe. It reports the last five years, using
all the data held through 2026-12-16.

## Operator decisions (2026-12-17)

- "do more research and let's come up with some good model instead of
  settling use other ml / dl models, think differently use PCA and other".
- The backtest window is Dec 2021 to Dec 2026, on all data. The operator
  chose this on a decision card. They were told that 2024-12 to 2026-10 is
  the spent holdout, and that 2026 is the constitution's forward-test year.
  `constitution.research_window` refuses 2026, so this run uses the paper
  books' data path (`rule_engine.LiveData`) to read through 2026-12-16. No
  constitution file was edited.
- The universe is the top 250 stocks. Each session, it takes the 250
  tradable stocks with the highest 20-session mean traded value at the
  previous close (`topdown_ml.restrict_to_top`). Traded value stands in for
  market cap, which the data does not hold point in time.
- The data gap the operator raised was a real one. Only 991 of 2,748 research
  stocks have a sector, and before this note a stock with no sector got no
  training target. `combine.neutral_target` now keeps such a stock's target,
  net of the market (HISTORY 2026-12-17). Research 229's figures were made
  with the gap. This run re-runs its three books with the fix.

## Pre-registration (written before the run's results were read)

Seven books, run once. Each is a 20-session swing book, long only, at 1x,
traded through `combine.screen_book`, at official fills and with spread and
impact. Every forecast is walk-forward: each year, or each month for the
linear books, is fitted only on targets that closed before it. The window
Dec 2021 to Dec 2026 is therefore out of sample for every model. The models'
settings were fixed before the run (A-176, A-177, A-178).

| # | Book | Inputs | Model |
|---|---|---|---|
| 1-3 | linear, ml_stock, ml_topdown | as research 229 | as research 229, with the sector fix |
| 4 | linear_pca | the 14 signals plus residual momentum and residual 5-day reversal | rank-IC weights, monthly |
| 5 | mlp | the same 16 | three 32-16-8 neural nets (Gu-Kelly-Xiu's NN3 shape), averaged, refitted each January |
| 6 | top_class | the same 16 | boosted classifier: will the stock land in its session's top tenth over the next 20 sessions? |
| 7 | ensemble | books 4, 5 and 6 | the mean of their three forecasts, in return units |

The residuals come from the stocks' daily returns over the 250 sessions
before each month, net of their top five principal components
(`research/pca_residuals.py`; Avellaneda and Lee 2010). Residual momentum
is the 12-1 month sum of residuals per unit of residual volatility (Blitz,
Huij and Martens 2011).

**What counts as success.** A book beats the linear book's net Sharpe at
realistic fills over Dec 2021 to Dec 2026. Its realistic Sharpe in that
window is above 0.5, and its full-history realistic Sharpe (2007 on) is
above zero.

## Sources

Every source below was fetched on 2026-12-17. Research 229's six sources
also apply.

1. Avellaneda and Lee, "Statistical arbitrage in the US equities market",
   *Quantitative Finance* 10(7), 2010.
   https://ideas.repec.org/a/taf/quantf/v10y2010i7p761-782.html. PCA
   factors of returns, with mean-reverting residuals traded. The PCA version
   made an average Sharpe of 1.44 from 1997 to 2007 after costs, but only
   0.9 from 2003 to 2007. Only the abstract was read; the full text is
   paywalled.
2. Blitz, Huij and Martens, "Residual momentum", *Journal of Empirical
   Finance* 18(3), 2011.
   https://ideas.repec.org/a/eee/empfin/v18y2011i3p506-521.html. Ranking on
   residual returns rather than total returns earns about twice the
   risk-adjusted profit, more steadily. Their residuals are net of the
   Fama-French factors, not PCA factors. That swap is ours.
3. Kelly, Pruitt and Su, "Characteristics Are Covariances", NBER w24540;
   *Journal of Financial Economics* 2019. https://www.nber.org/papers/w24540.
   Instrumented PCA: factor loadings that move with characteristics. Four
   factors explain the cross-section, and only eight characteristics matter.
   It is not built here; it is the next step if the PCA residuals help.
4. Poh, Lim, Zohren and Roberts, "Building Cross-Sectional Systematic
   Strategies By Learning to Rank", arXiv 2012.07149 (2020).
   https://arxiv.org/abs/2012.07149. Learning-to-rank models roughly triple
   the Sharpe of a momentum sort. A true pairwise or listwise ranker needs a
   library the project does not have (LightGBM or XGBoost). The top-tenth
   classifier is the nearest form scikit-learn offers, and it aims at the
   same failure research 229 found: getting the top picks right.
5. Gu, Kelly and Xiu (research 229, source 1): shallow neural nets (NN3)
   did best among their nets, and they average several seeds.

## Findings

**One book met the bar, and it is the top-down booster from research 229,
now with the sector fix on the top 250 stocks.** None of the four new models
met it.

Over Dec 2021 to Dec 2026, at realistic fills, it makes 0.58 Sharpe and +67%
in total, against the linear book's 0.35 and +27%. Over the full walk-forward
history (2007 to 2026), it makes 0.67, with halves of 0.73 and 0.63, and
0.51 at 2x costs.

All seven books are 20-session swings, long only, on the top 250. "Real"
means spread and impact are included. The window figures are daily net
returns over 2021-12-17 to 2026-12-15, compounded.

| Book | IC | Window Sharpe, official | **Window Sharpe, real** | Window return, real | Worst fall | 2022 | 2023 | 2024 | 2025 | 2026 | Full Sharpe, real (2007 on) | Halves | 2x costs |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| linear | 0.056 | 0.38 | 0.35 | +27% | -32% | -13% | +21% | +24% | +6% | -9% | 0.65 | 0.74 / 0.54 | 0.48 |
| ml_stock | 0.032 | 0.50 | 0.47 | +49% | -31% | +8% | +25% | +30% | -6% | -9% | 0.26 | -0.08 / 0.60 | 0.11 |
| **ml_topdown** | **0.071** | **0.61** | **0.58** | **+67%** | -32% | -6% | +51% | +16% | +2% | -4% | **0.67** | 0.73 / 0.63 | 0.51 |
| linear_pca | 0.054 | 0.28 | 0.25 | +15% | -31% | -13% | +15% | +18% | +7% | -10% | 0.58 | 0.78 / 0.32 | 0.42 |
| mlp | 0.047 | 0.14 | 0.10 | -1% | -33% | -14% | +41% | -5% | -1% | -13% | 0.24 | 0.11 / 0.39 | 0.09 |
| top_class | 0.008 | 0.37 | 0.35 | +27% | -35% | 0% | -1% | +26% | -8% | +11% | 0.25 | 0.31 / 0.18 | 0.20 |
| ensemble | 0.056 | 0.14 | 0.11 | -1% | -42% | -5% | +46% | -2% | -16% | -15% | 0.47 | 0.61 / 0.30 | 0.32 |

1. **The sector fix and the liquid universe changed research 229's verdict.**
   In research 229, top-down ML was the worst book (0.24). With every stock
   keeping its training target, and on the 250 most traded stocks, it is the
   best book, both in the last five years and since 2007. The fix gave the
   booster roughly three times the training rows. Its inputs, in order of
   importance: low volatility, 12-1 and 6-month momentum, market breadth,
   the market's two-year return, bank credit growth and Nifty P/E.
2. **The PCA residuals did not help.** Adding residual momentum and residual
   reversal to the linear book lowered it (0.35 to 0.25 in the window, 0.65
   to 0.58 since 2007). Blitz, Huij and Martens's result, built on
   Fama-French residuals in US stocks, did not carry over to PCA residuals in
   India's top 250.
3. **The neural net was the weakest.** Three small nets averaged make 0.10 in
   the window. Gu, Kelly and Xiu had 30,000 stocks and 94 characteristics;
   here the inputs are 16 signals on 250 stocks. That is probably too little
   for a net to beat trees.
4. **The top-tenth classifier traded rarely.** It made 623 trades in 20
   years, against about 2,000 for the others. Its probabilities seldom
   cleared the cost band, it was not active at all in 2022, and it is
   positive in only 4 of 20 years. Its window Sharpe (0.35) rests on few
   trades.
5. **Averaging hurt.** The ensemble averaged a good model with two weak ones
   and made 0.11.
6. **Every book lost in 2026**, except the classifier with its few trades.
   Top-down ML lost the least, -4%. The worst fall was about -32% for every
   book except the ensemble (-42%). That is a large drawdown for a 1x,
   long-only book.

**How much to trust it.** Seven books were tried, and the best was chosen
after the run. A 0.58 Sharpe over five years has a t-statistic of about 1.3,
so on its own it is not significant. The stronger evidence is the full
history: 0.67 at realistic fills over 20 years (t about 3), both halves
positive, 0.51 at 2x costs. But it fails the screen's "not a few lucky days"
check, as every book here does. The window runs into the spent holdout and
the 2026 forward year (operator's choice, above). Every forecast in it is
walk-forward, but this is the last unseen period for these models.

**Decision.** Top-down ML on the top 250 is the candidate for the agent's
swing book. Before it ranks anything, it needs:
- the run of record on the Mac, recorded in the experiment store (T-4747);
- 09:25 fills in place of official prints (T-4749);
- forward paper trading from now. That is the only test left that has not
  been seen.

The other four models are not pursued as they stand.

**Confidence.** Medium that top-down ML beats the linear book on the top
250. It wins both in the window and over 20 years, by a margin that holds at
2x costs. Low that its 0.58 Sharpe holds forward, given seven tries and a
-32% drawdown.

## Addendum: top 50 (operator, 2026-12-17: "check on top 50")

These are the same three books from research 229, now on the 50 most traded
stocks. Same window, same fills, same settings. This adds three more trials,
for ten in this note.

| Book | IC | Window Sharpe, real | Window return | Worst fall | 2022 | 2023 | 2024 | 2025 | 2026 | Full Sharpe, real |
|---|---|---|---|---|---|---|---|---|---|---|
| linear | 0.023 | 0.21 | +11% | -22% | -2% | +1% | +20% | +3% | -11% | 0.26 |
| ml_stock | 0.018 | -0.05 | -4% | -14% | 0% | -3% | 0% | 0% | 0% | 0.41 |
| **ml_topdown** | 0.034 | **0.35** | +28% | -37% | -5% | +10% | -2% | +6% | **+17%** | **0.57** |

All three books are weaker on the top 50 than on the top 250, because the
signals' IC halves or worse. Top-down ML still leads. It is the only book
that made money in 2026 (+17%), and it makes 0.57 since 2008, with halves of
0.54 and 0.60. The stock-only booster stopped trading after 2023: its
forecasts never cleared the cost band.

## Addendum: midcaps and smallcaps (operator, 2026-12-17)

The operator asked "so midcap stock backtest?" and "and top 100 smallcap".
The bands are ranked by 20-session traded value at the previous close:
midcaps are ranks 101 to 250 (SEBI's midcap band, by value, not market cap),
and smallcaps are ranks 251 to 350. The three books, window, fills and
settings are unchanged (`restrict_to_top(store, n, skip)`). This adds six
more trials, for sixteen in this note.

| Universe | Book | IC | Window Sharpe, real | Window return | Worst fall | 2022 | 2023 | 2024 | 2025 | 2026 | Full Sharpe, real | Halves | 2x costs |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Top 50 | linear | 0.023 | 0.21 | +11% | -22% | -2% | +1% | +20% | +3% | -11% | 0.26 | 0.22 / 0.32 | — |
| Top 50 | ml_topdown | 0.034 | 0.35 | +28% | -37% | -5% | +10% | -2% | +6% | +17% | 0.57 | 0.54 / 0.60 | — |
| Top 250 | linear | 0.056 | 0.35 | +27% | -32% | -13% | +21% | +24% | +6% | -9% | 0.65 | 0.74 / 0.54 | 0.48 |
| Top 250 | ml_topdown | 0.071 | 0.58 | +67% | -32% | -6% | +51% | +16% | +2% | -4% | 0.67 | 0.73 / 0.63 | 0.51 |
| Mid 101-250 | linear | 0.067 | 0.32 | +24% | -29% | -8% | +17% | -5% | +11% | +6% | 0.65 | 0.68 / 0.63 | — |
| Mid 101-250 | ml_stock | 0.034 | 0.48 | +48% | -36% | +2% | +30% | +8% | +2% | +2% | 0.36 | 0.10 / 0.69 | — |
| Mid 101-250 | ml_topdown | 0.082 | 0.41 | +36% | -35% | +1% | +38% | +4% | -8% | +1% | 0.56 | 0.51 / 0.62 | — |
| Small 251-350 | linear | 0.081 | 0.49 | +50% | -29% | -11% | +23% | +28% | +7% | -1% | 0.48 | 0.30 / 0.69 | 0.32 |
| Small 251-350 | ml_stock | 0.045 | 0.39 | +35% | -46% | -10% | +69% | +14% | -26% | +4% | 0.02 | -0.34 / 0.44 | -0.14 |
| Small 251-350 | ml_topdown | **0.096** | **0.60** | **+68%** | -34% | -14% | +66% | +11% | +6% | +1% | 0.45 | 0.21 / 0.72 | 0.29 |

1. **The signals get stronger down the size ladder.** Top-down ML's IC
   rises from 0.034 in the top 50 to 0.071 in the top 250, and to 0.096 in
   smallcaps. The linear book's rises the same way. Smaller, less-watched
   stocks are more predictable, as the limits-to-arbitrage finding in
   Hanauer and Kalsbach would lead one to expect.
2. **Costs eat more down the ladder.** Smallcaps' modelled spread and impact
   take about 24% of gross, against 17% in the top 250. The window Sharpe
   for smallcaps (0.60) is about the same as the top 250's (0.58), not
   higher.
3. **The top 250 has the steadiest record.** It has the highest full-history
   Sharpe (0.67) and the most even halves (0.73 / 0.63). Smallcaps' first
   half is weak (0.21), and they lost 14% in 2022.
4. **Stock-only ML is unreliable outside the top 250.** In midcaps its
   first half is 0.10, and in smallcaps its full history is 0.02, with costs
   taking 81% of gross.

**Decision (unchanged).** Top-down ML on the top 250 stays the candidate.
Smallcaps are worth a separate paper book only after the top 250 has a
forward record, and after the spread model is calibrated on smallcap fills
(A-154 and A-155 are least certain there).
