# 209 — The stock research agent: does one forecast over every signal family survive costs? (2026-11-28)

**Question.** Fourteen signals in four families (technical, flow, fundamental,
derivatives; `config/stock_research.yaml`), combined walk-forward by rank IC
(ADR-192), traded only where the forecast beats the round trip. Do the swing
(5 sessions, long only) and intraday (open to close, long and short) books
earn their costs on 2005-2023, and do they survive fills an order can get?

**Sources.** No web search: the method is ADR-192's (Grinold and Kahn's
IR ≈ IC × √breadth; Kakushadze, arXiv 1603.05937, cited there) and the
signals are this platform's own fields. Fundamentals: `fundamentals/annual.py`
(A-107, S-077). Futures OI: `data/derived/stock_fo_daily.jsonl` (research 162).
Re-pricing: the 2026-11-15 audit's minute-bar ratios (`logs/audit-2026-11-15/`,
HISTORY #95) and the spread and impact model (ADR-194, A-154, A-155).

**Findings.** Discovery data 2005-2023 only; each screen recorded once in the
experiment store. Numbers after the sector-join fix (HISTORY 2026-11-28); the
first fit without sectors gave intraday 2.35 and swing 0.26.

| Book | Trades | Net bps each | Net Sharpe | Halves | 2x costs | Years positive |
|---|---|---|---|---|---|---|
| Intraday, official open → close | 46,788 | +28.3 | 2.24 | 2.71 / 1.67 | 1.27 | 18 of 19 |
| Swing, 5 sessions | 7,790 | -9.7 | -0.19 | -0.57 / 0.31 | -0.78 | 10 of 19 |

The intraday book re-priced, same trades, 2018-11-01 to 2023-12-31, the 5,824
of 12,729 trades with minute bars (`logs/stock-research-2026-11-28/reprice.py`):

| Fill | Net Sharpe | Net bps each |
|---|---|---|
| Official open → official close | 0.86 | +11.1 |
| 09:25 bar → 15:10 bar, gate costs | 0.90 | +10.3 |
| Same, plus spread and impact (9.8 bps a side) | **-0.81** | **-9.2** |

1. Most of the 2.24 is pre-2018. From 2018-11 the official-fill book makes 0.86.
2. The 09:25 fill does not hurt this book (0.90). Its signals are all from the
   previous close, as HISTORY #95 found for rules like H-0161.
3. Spread and impact take all of it. The modelled 9.8 bps a side is about twice
   the remaining edge. The model is not calibrated (A-154, A-155), so the true
   figure could be better or worse.
4. Weights were similar in both books. The largest were low volatility (IC
   0.064 at 5 sessions), delivery rise (0.037), 12-1 momentum (0.036), 5-day
   reversal (0.032) and ROE (0.027). Book yield had a negative IC (-0.024) and
   got a negative weight. Futures OI build-up had almost no IC (0.005, 2021-2024
   only).
5. The swing book loses after costs: about 64% of its gross went to costs in
   the first fit, and over 100% after the fix.

**Decision.** Keep the agent running as a research and forward-test tool. Show
the 09:25 figure beside the screen on every list. Do not paper-trade or gate
either book as it stands. The next measurable steps: raise the intraday book's
band to include spread and impact (trade only the largest forecasts), and
re-test; calibrate A-154/A-155 from paper fills; a 20-session swing horizon,
where momentum and low volatility have more IC than costs.

**Confidence.** High that the official-fill figure overstates the book (same
finding as HISTORY #95 and research 184). Medium on the -0.81, because the
spread model is uncalibrated. Low on the fundamental signals' weight, because
they rank survivors only (S-077).

**Open questions.** Fundamentals cover survivors only (S-077). Futures OI runs
2021-07 to 2024-11 only (S-078). Macro and news are context, not inputs.
India macro series with release dates are coming from the macro data thread
(T-4736).
