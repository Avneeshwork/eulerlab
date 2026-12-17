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

Pending the run.
