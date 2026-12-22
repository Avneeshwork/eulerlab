# 241 — The operator's gold rule: opening range, fair value gap, retest

**Date:** 2026-12-22 · **Confidence:** high that the rule is built as written; high that it has not shown a profit after Delta's costs; low on its true size, because 47 new trades are few

**Result first: it fails.** On the eight months its own backtest never saw, it lost 2.3 bps a trade after Delta's costs (47 trades). On the document's own five years it made 0.3 bps a trade, about nothing. The rebuilt rule behaves like the document's: same worst fall, same good and bad years.

## Question

Operator, 2026-12-22: "for gold use this strategy", with `gold_strategy_documentation.md` attached. The test plan was approved with "go".

## Sources

- The operator's document (sha256 starts `307aaada`), sent 2026-12-22. Not copied here. Its rules are in the card, H-0390.
- Prices: https://data.binance.vision, futures XAUUSDT and spot PAXGUSDT, downloaded 2026-12-22 for research 240.
- Delta's fees: research 240 and A-193.

**Not found:** no search for published work on gold opening ranges was made in this round. The document cites none.

## What the document says and what is so

| Document | Check |
|---|---|
| Five years: +7.6%, 462 trades, worst fall −24.7% | About 0.7 bps of the position a trade: $761 over 462 trades, on a position of about 2.5 times $10,000 |
| Example ATR(14) of $18.50 | The median 5-minute ATR between 11:30 and 16:00 UTC was $6.04 in 2026 on XAUUSDT and $2.34 in 2021 on PAXG |
| Stop is 0.8 ATR with a 0.4% floor | The floor sets the stop on about 99% of bars |
| Target is 3.5 ATR | Nearer than the stop on 205 of 390 trades in the document's window |
| 11:00 GMT is the London open | London trading starts at 07:00 or 08:00 GMT. 11:00 was kept because it is what the document tested |

## Method

H-0390 was committed before any signal was looked at. `strategies/studies/gold_orb_gap.py`, `make gold-orb-gap DIR=…`. Settings are the document's "Optimized" column. Prices are walked minute by minute, the stop first. A limit order fills only when price trades through it or a minute opens at it or better. Bars outside spot gold's hours are dropped, so ATR and EMA match a gold chart. The control enters on 20 random other days at the same minute, with the same side, stop and target distances. A second run was byte-identical.

## Findings

| | Unseen: 2026-04-30 to 2026-12-14 | Document's window: 2021-04-30 to 2026-04-29 |
|---|---|---|
| Prices | Binance gold futures | PAXG spot |
| Trades | 47 | 390 (document: 462) |
| Win rate | 44.7% | 50.5% (document: 48.7%) |
| Gross bps a trade | +1.4 | +4.0 |
| Random entries, gross | −0.1 | −0.5 |
| Cost at Delta | 3.7 | 3.7 |
| **Net bps a trade** | **−2.3** (t −0.41) | **+0.3** (t 0.19) |
| Halves, net | +4.6 / −11.0 | −3.5 / +3.5 |
| Net at the document's cost, $0.42 an ounce | +0.4 | +2.1 |
| Exits: target / stop / 16:00 | 14 / 18 / 15 | 128 / 100 / 162 |
| 100 becomes, 10% of balance a trade | 99.9 | 100.1 (worst fall −1.0%) |
| 100 becomes, 1% risk a trade | 97.0 (worst fall −10.0%) | 103.5 (worst fall −24.7%) |

Net bps by year in the document's window: 2021 −0.1, 2022 +1.1, 2023 −11.0, 2024 −1.6, 2025 +4.5, 2026 to April +16.8. The document also has 2023 as its worst year and 2026 as its best.

1. **The rebuild is sound.** On another price source it gives the same worst fall and the same ranking of the best and worst years.
2. **There is a small move, about the size of the cost.** Over the five years the entry beats random entries by 4.5 bps (t 2.65). The settings were chosen on those years, so part of that is fitting. On new data the gap is 1.5 bps (t 0.26).
3. **Delta's cost takes it.** Even free of fitting, +4.0 gross against 3.7 of cost leaves nothing. At twice the cost it loses in both windows.

## Limits

- 47 trades cannot tell a small edge from none: the unseen result is uncertain by about 11 bps either way.
- PAXG is a token, thin before 2024 (research 240), not spot gold. The document used spot gold.
- Delta's slippage is a guess from two moments (A-193). Fills at a limit are modelled, not observed.
- Whole-ounce rounding is left out of the 1% sizing.
- Points the document leaves open were settled in the card before the run: a blocked side stays blocked for the day, and an unfilled order still uses up the day.

## Decision

H-0390 is rejected and not retuned. The document's ADX and RSI variant was not run; the document itself puts it at +8.45% against +7.61%, too small a difference to change this.
