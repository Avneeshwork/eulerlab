# ADR-252 — Strategies on the chart: three kinds of evidence, never mixed, and no score for a live signal

**Context.** Operator, 2026-12-24: "add my strategies to show on chart with their signal based on what i have chosen". Step 4 of the chart plan.
**Options.** (a) Run every strategy again on whichever symbol is on screen; (b) draw only what is stored; (c) draw stored trades, and run live only the minute rules whose code already judges one candle at a time.
**Choice.** (c), in `live/marks.py`. Past trades come from the latest report, paper trades from the newest paper deployment with fills, live signals from `paper_scan.first_plan` and `bracket.run`, the same functions as the backtest.
**Why.** (a) is a backtest nobody counted: scoring a rule on symbol after symbol until one looks good is the search the trial counter exists to catch. (b) shows nothing during the session.
**Cost if wrong.** A misleading picture on one page. Nothing here places an order.

**Rules that follow.**

- A live signal shows its own trades and never a win rate. If the rule has no stored trades on the symbol, the chart says "not tested on this symbol".
- The gate's verdict is beside every name, in the menu and on the chart.
- A signal comes from finished one-minute candles, whatever candle size is shown. Once said, it is kept and not judged again, even if the venue corrects a candle. A restart of the workbench judges the day again.
- Live rules run only on their own market: 10 on Delta coins, 4 on NSE. They are long only, one trade a day, flat at the close.
- Minute candles up to `holdout_end` are never read, not even as warm-up. With no `holdout_end`, nothing runs.
- A trade stored without a time is drawn on an intraday chart at that day's first candle going in and its last coming out.
- New paper fills carry their minute (`at`). A paper deployment replays from its start, so older fills gain it on its next run.
