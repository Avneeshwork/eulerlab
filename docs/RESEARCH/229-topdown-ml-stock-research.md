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
forecasting in the same year (2008, after three years of history), so all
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

Pending the run.
