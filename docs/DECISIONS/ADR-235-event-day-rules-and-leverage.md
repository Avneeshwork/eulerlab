# ADR-235 — Five event-day stock rules, and leverage only on what passes

**Context.** Operator, 2026-12-22: research more intraday stock strategies, up to 4x leverage; plan approved with "go". Price-pattern rules here rarely clear costs; event rules came closest.
**Options.** (a) More price patterns at 4x; (b) five event rules at 1x first, 4x only for passes; (c) tune the four PAPER scalps.
**Choice.** (b): H-0391 to H-0395, 09:20 to 15:10, spread and impact charged (ADR-194), one shared bar in `strategies/studies/event_day_rules.py`, no gate entry and no ledger trial. Leverage puts 10% of the balance in each trade as margin, so 4x is a 40% position; the paper-rated books get the same run for comparison.
**Why.** Leverage multiplies a rule's losses as well as its gains and saves only brokerage, so it cannot rescue a rule that fails at 1x.
**Cost if wrong.** A rule that would pass only at the lower cost of a larger order is missed; the write-up shows gross and cost apart so that can be seen.

**Amended before any run, 2026-12-22:** the price floor uses the raw previous close, because old minute bars are scaled for later splits; a QIP filing's first three PDF pages count as its text.

**Output:** each trade is written to `trades.csv` beside `results.json`, so it can be checked against daily prices.
**Reading fix, 2026-12-22:** the first run on the Mac crashed on two file layouts and silently skipped every results and old press-release time. Only the file reading was changed, with a test. No rule or threshold moved.
