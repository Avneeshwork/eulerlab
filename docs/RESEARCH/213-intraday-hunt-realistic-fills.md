# 213 — Intraday strategy hunt at realistic fills (pre-registration, then results)

**Question.** Is there an intraday rule on NSE cash stocks or the Nifty (traded as
NIFTYBEES) that clears realistic costs at 1x and gets anywhere near the operator's
target of about 50% a year?

**Pre-registered 2026-11-29, before any run.** Results are appended below this
section; nothing above the results line is edited after the first run.

## Frame (fixed before running)

- Data: `minute_six_parts` snaps, 412 F&O-universe stocks, 5-minute closes,
  2018-11-01 to 2025-12-23; Nifty 50 minutes (Angel then Kite); daily price panel,
  delivery, stock futures OI (2021-07 to 2024-12), NSE results announcements (2021-07 on).
- A decision uses a completed 5-minute close; the fill is the open of the next
  traded minute. Earliest entry 09:25 decision (09:26 fill). Exit 15:10.
- Costs: NSE intraday statutory charges for the position size
  (`costs.router.fill_cost`) plus per side max(2 bps, half-spread bucket + square-root
  impact, k = 1) — the `intraday/fill_price.py` model. Also reported at 2x costs.
- Capital Rs 10 lakh, 1x gross, positions equal-weight within the day.
- Liquid: 20-session mean traded value >= Rs 20 crore, price >= Rs 50.
- Selection on 2018-11 to 2022-12 only; one parameter set per family is carried to
  2023-01 to 2025-12, which is the only number quoted as out of sample. (2023-25 has
  been seen by earlier research, so it is "less seen", not unseen.)
- Every configuration run is appended to `data/derived/trials.jsonl`
  as `research212|intraday|...` (scratch prefix; this note is 213).
- Bar to carry forward: OOS net Sharpe >= 1.0, IS net Sharpe >= 1.0, positive at
  2x costs over the whole window, and a deflated Sharpe above zero given the number of
  trials in this note.

## Families and their grids

1. **Cross-sectional early momentum / reversal.** Rank liquid stocks at 09:45, 10:15
   or 11:15 on return since the 09:20 fill; long top / short bottom (n = 5 or 10),
   or the reverse; hold to 15:10.
2. **Beta-residual reversal.** Same times; residual = stock return minus 60-day beta
   x Nifty return over the same window; fade the most extreme residuals, n = 5 or 10.
3. **Gap and go / gap fade with confirmation.** Gap at 09:21 open vs previous official
   close, |gap| >= 2% or 3%; at 09:35 or 09:50 trade with the gap if the first window
   extends it, against it if it reverses; to 15:10.
4. **Opening range breakout.** 09:20-09:50 range; enter on the first 5-minute close
   beyond it until 11:30, stop at the other side of the range, else 15:10; only
   stocks whose gap is >= 1% (in-play filter) vs all liquid.
5. **Index intraday momentum (Gao, Han, Li and Zhou 2018).** Nifty return previous
   close to 09:50 decides the 14:40-15:10 Nifty trade; also previous close to 12:20.
6. **Index lead-lag.** Stocks whose return from 09:20 to 10:15 lags their beta x Nifty
   move most, traded in the Nifty's direction when |Nifty| >= 0.5% (H-0078 retested at
   realistic fills on the beta-adjusted form).
7. **OI build-up.** Previous day: price up and OI up >= 5% (long build-up) vs price
   down and OI up (short build-up); trade the next day 09:25-15:10 with, and against.
8. **Participant flow on the index.** FII net index-futures change in the top or bottom
   fifth of the previous 250 sessions; trade Nifty 09:25-15:10 with it.
9. **Results mornings.** Stocks with results announced after the previous close: trade
   in the direction of the 09:20-09:50 move (and against it), 09:50 to 15:10.
10. **ML ranking.** Ridge and gradient boosting on 12 pre-registered features at 10:15
    (returns 09:20-10:15, gap, 1/5/20-day returns, volatility, delivery, overnight
    20-day mean, beta residual, results flag, Nifty move), target 10:15-15:10 return;
    walk-forward yearly refits on all earlier years; long top 5 / short bottom 5.

## Red flags to check on any survivor

- Survivorship: the minute universe is the stocks with Kite/Angel minute files, not the
  F&O list as it was each day.
- Fill at the next-minute open is optimistic for a stop or a breakout in a fast tape.
- Impact model k = 1 is not calibrated (A-155).

---

## Results

(appended after the runs)

### Round 1 (families 1-7, 9): run 2026-11-29

48 configurations logged (the first run of family 5 also logged 12 empty family-1
entries because of an exit-fill bug, since fixed; those 12 count as trials anyway).
Every configuration is negative net in both halves. Typical cost is 19-23 bps a round
trip (statutory about 8 bps at Rs 1 lakh a position, plus 6-7 bps a side of spread and
impact on the median name); the best gross edges are 4-12 bps a trade. Table below.

### Round 2, pre-registered before running (2026-11-29)

- R2a. Large caps only (20-session traded value >= Rs 500 crore), 3 a side or the
  in-play list capped at 6: F1 momentum 11:15 n=3, F3 gap-and-go 2% at 09:50, F4 ORB in-play.
- R2b. Tails: results mornings with |09:20-09:50| >= 2%, with the move; gaps >= 4%
  extended by 09:50, with the gap.
- R2c. ML: HistGradientBoosting on the 13 features listed under family 10, decision
  10:15, target 10:15-15:10 return demeaned by day, refit each January on all earlier
  years (first test year 2020). Top/bottom 5 on all liquid; same with |prediction| >=
  25 bps only; top/bottom 3 on large caps.
- R2d. FII index-futures net change vs its 250-session distribution, top or bottom
  fifth: Nifty 09:25-15:10 with the flow.
- R3 (added before running, after round 2 failed): H-0146, the best intraday rule the
  project holds at plain 2 bps fills, repriced here with spread and impact; entry at the
  09:21 open (its own 09:20 timing) and at 09:26. Rs 1 lakh a position as the card.
- R4 (added before running): the project's two event rules with the best realistic
  figures, repriced here: H-0187 (results morning with a >= 5% close-to-close
  reaction: next session, with the reaction, 09:26 to 15:10) and H-0096 (short a stock on
  its first F&O ban day, 09:26 to 15:10). Rs 1 lakh a position. Then one event book:
  H-0146 + H-0187 + H-0096 on shared capital, each Rs 1 lakh, at most ten open.

### Results table (all at the frame's costs; Sharpe is net, daily, 1x on Rs 10 lakh)

| Config | Trades | Gross bps | Cost bps | Net bps | IS 2018-22 | OOS 2023-25 | All | CAGR |
|---|---|---|---|---|---|---|---|---|
| F1 cross-sectional momentum/reversal, 12 configs | 17-35k | -3.8 to +3.8 | 23 | -19 to -27 | -3.6 to -8.9 | -3.1 to -8.6 | <= -4.2 | about -40% |
| F2 beta-residual reversal, 6 | 16-32k | -3.5 to +1.7 | 23 | -21 to -27 | <= -3.6 | <= -4.8 | <= -4.1 | |
| F3 gap-and-go / fade with confirmation, 8 | 45-57k | -1.3 to +6.1 | 21 | -15 to -23 | <= -2.3 | <= -3.1 | <= -2.6 | |
| F4 opening-range breakout, 2 | 17.6k | 2.4 / 4.6 | 21 | -18 / -16 | -4.0 / -3.2 | -4.7 / -4.1 | | |
| F5 Nifty intraday momentum (Gao et al.), 4 | 1.7k | -0.5 to +2.4 | 8 | -5.7 to -8.5 | <= -1.1 | <= -2.1 | <= -1.5 | |
| F6 index lead-lag, 2 | 0.9-1.8k | -2 / 6.6 | 23 | -17 / -25 | -0.6 / -0.8 | 0.1 / 0.0 | | |
| F7 OI build-up with/against, 4 | 2-6k | -4.3 to 4.3 | 19 | -15 to -24 | | | -0.9 to -2.4 | |
| F9 results mornings with/against 09:20-09:50 | 1.6k | +12.2 / -12.2 | 21 | -8.9 / -33 | | | -0.6 / -1.3 | |
| R2a large caps: momentum 11:15 n=3 | 7.7k | 9.4 | 11.7 | -2.3 | 0.19 | -1.03 | -0.42 | |
| R2a large caps: gap-and-go / ORB | 6-9.6k | 5.2 / 9.2 | 11 | -5.9 / -2.1 | | | -0.68 / -0.50 | |
| R2b tails (results move 2%, gap 4%) | 0.3k / 17k | -2.5 / 4.7 | 21-23 | | | | -0.79 / -2.18 | |
| R2c ML ranking (gradient boosting, walk-forward), 3 | 0.4-15k | 1.1 to 7.3 | 12-36 | -5 to -35 | | | -0.87 to -3.3 | |
| **R3 H-0146 at 09:21, impact k=1** | 9,073 | **27.6** | 18.8 | 8.8 | 1.22 | **-0.01** | 0.80 | 11.0% |
| R3 H-0146 at 09:26 | 9,073 | 22.1 | 18.8 | 3.3 | 0.74 | -0.64 | 0.30 | 3.4% |
| **R4 H-0187 results follow-through** | 303 | 63.7 | 22.4 | **41.3** | 0.31 | **1.60** | 1.01 | 1.8% |
| R4 H-0096 first ban day short (liquid) | 514 | 29.3 | 17.6 | 11.6 | 0.41 | 0.38 | 0.35 | 0.8% |
| **R4 event book (H-0146 + H-0187 + H-0096)** | 9,756 | 29.2 | 18.9 | 10.3 | 1.25 | 0.48 | **0.97** | **14.3%** |

H-0146 at impact k = 0 / 0.5 (spread only / half the model): all-window Sharpe 1.14 / 0.97,
OOS 0.29 / 0.15. By year at k=1 (mean daily x 252): 2018 0.4%, 2019 4.5%, 2020 30%,
2021 33%, 2022 14%, 2023 10%, 2024 -8%, 2025 -2%. The harness reproduces research 171's
gross figure (27.6 vs 27.53 bps), so the fill and universe logic match the card.

R2d (FII index-futures flow on the Nifty), run after the participant files came back from
B2: 458 trades, 1.65 bps gross against 8 bps cost, Sharpe -0.73 (IS -0.20, OOS -1.37). Dead.

### Findings

1. **No intraday rule here clears the bar.** 68 configurations logged
   (`research212|intraday|...` in `trials.jsonl`). With 67 tries over seven years, a
   pure-luck best Sharpe is about 0.9; nothing beats that out of sample.
2. **The wall is cost, not signal.** Many families have positive gross Sharpe (up to
   1.7 in large caps), but 4-10 bps a trade. A realistic round trip is 11-12 bps in
   Rs 500 crore+ names and 19-23 bps in the median F&O stock (statutory charges about
   8 bps at Rs 1 lakh a position, the rest spread and impact).
3. **Only event-type rules have a gross edge above cost** (H-0146 27 bps, H-0096 29,
   H-0187 64). They trade rarely, so at 1x they use little capital.
4. **H-0146 is decaying.** At realistic costs it made 30%+ in 2020-21 and lost in 2024
   and 2025. Its gate Sharpe of 1.40 (2 bps fills) overstates it.
5. **50% a year at 1x intraday is not achievable on this evidence.** It needs about
   20 bps net a day on all the capital. The best combined book makes about 4-6 bps a day
   in its good years and is flat lately: 14% CAGR over 2018-25, -5% in 2025.

**Decision.** Nothing goes to the gate from this note. The event book (H-0146 +
H-0187 + H-0096) is the best intraday candidate and is worth forward paper trading at
live prices only, to measure real fills against the k = 1 impact model.
**Confidence:** high that the broad families fail at these costs; medium on the event
rules (few trades, survivorship in the minute universe, uncalibrated impact).
**Open:** calibrate impact from live-price paper fills (A-155); the minute
universe is today's files, not each day's F&O list.

### Round 3 results (2026-11-29)

| Config | Trades | Gross bps | Cost bps | Net bps | IS | OOS | All | CAGR |
|---|---|---|---|---|---|---|---|---|
| I1 Nifty gap 0.75% fade / follow | 261 | 0.5 / -0.5 | 8 | -7.5 / -8.5 | | | -0.28 / -0.32 | |
| I2 expiry-day follow | 365 | 2.6 | 8 | -5.4 | -0.17 | -1.37 | -0.58 | |
| **I3 Nifty reversal after a 1.5% day** | 177 | 29.8 | 8 | **21.8** | 0.62 | 0.78 | 0.58 | 5.2% |
| I4 high-VIX fade of the first hour | 322 | 5.6 | 8 | -2.4 | 0.18 | -1.19 | -0.11 | |
| E1 8% movers, next day follow | 2,522 | -39.8 | 25 | -65 | | | -1.73 | |
| E1 8% movers, next day fade | 2,522 | 39.8 | 25 | 14.5 | 0.54 | 0.16 | 0.39 | 4.5% |
| E2 3x value spike, follow / fade | 4,895 | -4.2 / 4.2 | 24 | | | | -2.0 / -1.4 | |
| E3 250-session-high break, large caps | 852 | -2.9 | 11 | -14 | | | -0.59 | |
| Half I3 + half event book (one sizing check) | | | | | 1.22 | 0.70 | 1.03 | 10.0% |

I3's return is mostly 2020 (+24.5% of its +38% total); outside 2020 it makes 1-8% a year.
I3 and the event book correlate 0.22. E1 fade has a large gross edge (40 bps) but swings
from +31% to -16% by year. 79 configurations are now logged for this note.

**Round 3 finding.** Two more rules with a gross edge above cost (I3, E1 fade), both too
rare or too unstable to change the answer. The best book is still about 10-14% a year at
Sharpe about 1, losing a little in 2025.
