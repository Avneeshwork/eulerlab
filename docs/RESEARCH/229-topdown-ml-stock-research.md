# 229 — Top-down machine learning for the stock research agent (2026-12-17)

**Question.** The stock research agent (ADR-222, research 209) adds fourteen
stock signals with fixed linear weights, and its books lose money once fills
pay spread and impact. Can a top-down model do better after costs? The model
reads the market's state first, then the sector's, then the stock's, and uses
gradient-boosted trees that let a signal's weight change with the market.

## Pre-registration (written before any real-data run)

Three books, and only three. Each is a 20-session swing book: long only, at 1x,
the engine's own costs and checks, traded only where the forecast beats the
round trip (`combine.entries`). Each is fitted walk-forward, and each starts
forecasting in the same year (three years after the data's first session), so all
three screens cover the same sessions. The data is discovery only, 2005 to
2023-12-31.

| # | Book | Inputs | Model |
|---|---|---|---|
| 1 | linear | the 14 signals | `combine` rank-IC weights, monthly, as now |
| 2 | ml_stock | the 14 signals, z-scored | boosted trees, refitted each January; the target is net of the sector |
| 3 | ml_topdown | the 14 signals, plus 10 market and 7 macro features, plus 6 sector features, plus a sector model's forecast | boosted trees, refitted each January; the target is net of the market only, so sector choice counts |

The settings are fixed in `research/topdown_ml.py` and were not tuned (A-176).
Each book is screened twice. The first screen uses official fills. The second
adds spread and impact (`fill_price.PriceModel`, A-154 and A-155).

**What counts as success.** Book 3 beats book 1 on net Sharpe at realistic
fills, in both halves, and its net Sharpe at realistic fills is above zero.
Anything less is a failure, and gets reported as one. If book 2 beats book 1
but book 3 does not beat book 2, the gain came from the trees, not from the
top-down view.

**Trials.** Three screens, run once. They were run on a copy of the data in
the cloud, and that copy is not the experiment store of record. The operator
records them with `make topdown-ml` on the Mac (T-4746), and that command
writes them to the store, so they count toward the bar.

## Sources

Every source below was fetched on 2026-12-17.

1. Gu, Kelly and Xiu, "Empirical Asset Pricing via Machine Learning", NBER
   w25398 (2018); *Review of Financial Studies* 33(5), 2020.
   https://www.nber.org/papers/w25398. Trees and neural nets beat linear
   models because they capture interactions between predictors. Momentum,
   liquidity and volatility are the strongest predictors.
2. Hanauer and Kalsbach, "Machine learning and the cross-section of emerging
   market stock returns", *Emerging Markets Review* 55, 2023.
   https://ideas.repec.org/a/eee/ememar/v55y2023ics1566014123000274.html.
   Non-linear models beat linear ones out of sample in emerging markets, and
   still do after costs and after restricting to large stocks. The abstract
   does not say whether India is in the sample. We could not confirm that.
3. Moskowitz and Grinblatt, "Do Industries Explain Momentum?", *Journal of
   Finance* 54(4), 1999.
   https://ideas.repec.org/a/bla/jfinan/v54y1999i4p1249-1290.html. Industry
   momentum explains much of stock momentum, and it stays profitable after
   controls.
4. Cooper, Gutierrez and Hameed, "Market States and Momentum", *Journal of
   Finance* 2004. The original could not be fetched. We read it as cited in
   Avramov, Cheng and Hameed, "Time-Varying Liquidity and Momentum Profits",
   Queen's working paper FIN 14-7, 2014,
   https://www.qub.ac.uk/schools/queens-business-school/research/working-papers/papers/Filetoupload,669387,en.pdf.
   The market's return over the last two years predicts momentum payoffs, and
   profits are confined to up markets. The same paper finds momentum is weaker
   when the market is illiquid.
5. Daniel and Moskowitz, "Momentum Crashes", NBER w20439; *Journal of
   Financial Economics* 122(2), 2016. https://www.nber.org/papers/w20439.
   Momentum crashes are partly forecastable. They come after market falls,
   in high volatility, when the market rebounds. A dynamic weight roughly
   doubles momentum's Sharpe.
6. Molchanov and Stangl, "The myth of business cycle sector rotation",
   *International Journal of Finance and Economics*, 2023.
   https://mro.massey.ac.nz/items/ccadcb8d-2658-456b-9aab-4ba840fba845.
   Sector rotation by the business cycle earns little, and that disappears
   after costs. This is the warning for the sector layer.

India-specific: "Cross-sectional Return Predictability in Indian Stock
Market" (SSRN 3838938, 2021; the authors are not shown on the page) finds
momentum, cash-flow-to-price, size and short-term reversal predict Indian
returns from 1994 to 2018. Chaudhuri, Ghosh and Eram (SSRN 2966591, 2017)
find boosting is the best single model for Indian firms. That study is small
and reports error metrics, not trading returns, so it carries little weight
here.

## Findings

**FAILED against its own bar.** The top-down booster has the best rank IC
of the three books, but it has the worst book. At realistic fills it makes
0.24 Sharpe, against the linear book's 0.75. The trees did not help either:
the stock-only booster makes 0.32.

These are 20-session swing books, long only. They were run on 2007-01 to
2023-12 discovery data, about 2,000 trades each, with the same sessions for
every book. "Realistic" means official prints plus modelled spread and
impact (A-154, A-155).

| Book | IC (21 sessions) | Net Sharpe, official | Net Sharpe, realistic | Halves, realistic | 2x costs, realistic | Net bps a trade, realistic | Years positive, realistic | Cost share, realistic |
|---|---|---|---|---|---|---|---|---|
| linear | 0.071 (t 6.2) | 0.98 | **0.75** | 0.97 / 0.55 | 0.60 | +153 | 12 of 17 | 15% |
| ml_stock | 0.049 (t 7.2) | 0.54 | 0.32 | 0.29 / 0.36 | 0.17 | +65 | 10 of 17 | 29% |
| ml_topdown | **0.085** (t 6.9) | 0.43 | 0.24 | 0.18 / 0.30 | 0.08 | +47 | 10 of 17 | 37% |

1. **Ranking all stocks better is not the same as picking the best few.**
   The top-down model ranks the whole cross-section better (IC 0.085 against
   0.071). The book only buys the few stocks whose forecast clears the cost
   band, and those picks earned less. The IC gain is spread across the middle
   of the ranking, where nothing is traded.
2. **The trees lean on the stock signals first, then on the market.** In
   every year's permutation importance, low volatility, 12-1 momentum and
   6-month momentum come first. The market's two-year return (`mkt_ret_500`,
   the Cooper-Gutierrez-Hameed state), its breadth and its volatility come
   next. From 2012, Nifty P/E appears. In 2023, bank credit growth appears.
   So the model did learn a market-dependent weighting. It did not turn that
   into better picks.
3. **The sector layer had thin coverage.** Sectors come from today's ISIN
   map, and only 991 of 2,748 symbols have one. Most delisted and renamed
   stocks have no sector, so the sector inputs were NaN for many past stocks.
4. **The linear book at 20 sessions makes money at realistic fills, which
   it does not at 5 sessions.** Research 209's 5-session book made -0.19.
   This one makes 0.75, with 12 of 17 years positive and 0.60 at 2x costs.
   It fails the "not a few lucky days" check at realistic fills, and its
   second half is weaker (0.55). This answers T-4712's question. It is not
   a gate verdict.
5. **Bad years are the same for all three books.** 2008, 2011, 2018 and
   2019 lose in all three, so the market model did not protect against
   them. Daniel and Moskowitz's crash states (2008-09) were not avoided.

**Decision.** Do not replace the agent's linear forecast with either
booster. Keep `research/topdown_ml.py` as the tool for further top-down
questions. Two follow-ups are worth one pre-registered screen each: the
20-session linear book as the agent's swing book (T-4749), and the market
layer used as a position-size dial on the linear book, rather than as tree
inputs (T-4750). That second one is closer to Daniel and Moskowitz's dynamic
weighting.

**Confidence.** High that the boosters do not beat the linear book here: the
gap is large in both halves and at both fill models. Medium on the linear
book's 0.75, because the spread and impact model is uncalibrated and the
fills are official prints, not 09:25 bars.

**What differs from the run of record.** The cloud copy had no bulk-deal or
SAST files from B2 (2,169 files skipped). None of these signals reads them.
The first ml_stock run used a scale that could see up to 20 sessions of the
next January's outcomes; it was fixed, and the table shows the rerun (the
first run's realistic Sharpe was also 0.32). The pre-registration said the
first forecast year was 2008. It is 2007, because the research data starts
in 2004, not 2005. `make topdown-ml` on the Mac is the run of record (T-4747).

**Open questions.** Does a point-in-time sector map raise the sector layer's
coverage, and does that change anything? Does the market layer help as a
position-size dial (T-4750)?
