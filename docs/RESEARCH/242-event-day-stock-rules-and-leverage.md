# 242 — Five event-day stock rules, and what 4x leverage does (2026-12-22)

**Question.** Operator, 2026-12-22: "research separately on more stock trading strategy intraday
can be go to 4x leverage". Plan approved with "go". Read as NSE stocks, in and out the same day.

**Renumbered at merge, 2026-12-22.** This study was written as research 240, ADR-233, H-0384 to
H-0388, A-190 and A-191. Another study took the same numbers the same day, so it became research
242, ADR-235, H-0391 to H-0395 (same order), A-196 and A-197. Older commits, and result files
already on the Mac, use the old numbers. No rule or result changed.

## Short answer

1. **FAILED: no rule passed at 1x**, so none was run with leverage (ADR-235). The QIP
   rule was the worst: it lost 0.40% a trade after costs.
2. **The other four make a little after costs, and none is told apart from luck.** The bar asked
   for a t of 2; the best reached 0.95.
3. **Leverage on the six older paper-rated rules raised growth and losses together.** H-0146 on
   ₹10 lakh: worst fall 13% at 1x, 44% at 4x, with one day of -22%.

## The five rules at 1x (₹1 lakh a trade, 09:20 to 15:10)

Bps a trade; 1 bp is 0.01%. Costs are intraday charges plus spread and price impact (ADR-194).
Control = the same trade on nearby days with no event, before costs.

| Card | Rule | Trades | Before costs | Control | After costs | t | At 2x costs | First / second half |
|---|---|---|---|---|---|---|---|---|
| H-0391 | Short a new listing at the 30-day anchor unlock | 252 | +66.5 | +17.1 | +26.4 | 0.95 | -13.8 | +16.9 / +30.1 |
| H-0392 | Short after a QIP launch | 103 | -5.3 | -1.6 | -40.0 | -1.55 | -74.7 | -30.5 / -42.0 |
| H-0393 | Trade Nifty 50 and Next 50 changes | 129 | +46.0 | -5.6 | +25.5 | 0.39 | +5.1 | +72.8 / -19.6 |
| H-0394 | Fade a gap caused by a rival's results | 266 | +43.0 | +16.1 | +16.3 | 0.34 | -10.5 | +65.3 / -17.8 |
| H-0395 | Fade a jump after a press release | 80 | +60.2 | +23.6 | +32.5 | 0.84 | +4.8 | +37.7 / +29.1 |

| Card | Failed checks | Without its best day |
|---|---|---|
| H-0391 | t, 2x costs | +19.6 |
| H-0392 | all six | -46.3 |
| H-0393 | t, second half | +8.8 |
| H-0394 | t, second half, 2x costs | -1.5 |
| H-0395 | t | +21.8 |

- **H-0391 is the nearest to something.** Before costs t is 2.73 and the move is four times the
  control's, so the unlock effect looks real. New listings cost 40 bps a round trip, which takes
  most of it. By year: -41.7 (2019), +40.7, -17.9, -29.4, -3.7, +114.2 (2024): one good year carries it.
- **H-0395**: shorting after an upward jump made +106 bps before costs, buying after a fall lost
  46. That split was seen after the fact and is not a rule.

### H-0392 was run twice, on different data

The first run traded 8 of 121 events and showed +35.7 bps. Minute bars had been fetched for only 17
launches, because the PDF text that found the rest was read later. The missing bars were then
downloaded (2,301 stock-days) and the unchanged rule run again: 103 trades, -40.0 bps. That is the
result. The other 18 events were dropped by the card's own limits: 11 not in series EQ, 5 under
₹20, 2 on the SME platform.

- **The word test is loose.** Read by hand, 39 of the 121 filings are pricing, closing or other
  notices. The 82 real launches alone did worse: 71 trades, -67.8 bps (t -2.40), and -32.1 before
  costs. This split was made after the first run, so it describes and does not test. The stocks rose
  about as much as a trade costs, so buying would not have paid either.
- ZENTEC 2024-08-26 was locked at its upper limit at the exit, so its loss is understated.
- The fill also gave renamed stocks their daily prices. That moved H-0394 from 266 trades and
  +16.3 bps (t 0.34) to 274 trades and +11.9 bps (t 0.37). It fails the same checks. The tables
  above keep the first run. No other card changed.

## Leverage on the six paper-rated rules

2021-11-01 to 2024-10-15. Each trade uses 10% of the balance as margin, so 4x is a position of
40% of the balance. A position is closed when its loss reaches 80% of its margin (A-197).

| Card | Start | Yearly growth 1x / 2x / 3x / 4x | Worst fall 1x / 4x | Worst day at 4x |
|---|---|---|---|---|
| H-0115 | ₹10 lakh | 1% / 10% / 18% / 26% | 10% / 26% | -8% |
| H-0118 | ₹10 lakh | 4% / 11% / 18% / 25% | 7% / 24% | -16% |
| H-0121 | ₹10 lakh | 3% / 11% / 18% / 25% | 6% / 19% | -15% |
| H-0124 | ₹10 lakh | 0% / 1% / 3% / 4% | 4% / 12% | -2% |
| H-0132 | ₹10 lakh | 17% / 49% / 76% / 108% | 12% / 38% | -17% |
| H-0146 | ₹10 lakh | 31% / 78% / 124% / 185% | 13% / 44% | -22% |
| H-0115 | ₹1 lakh | -3% / -6% / -9% / -13% | 15% / 50% | -8% |
| H-0118 | ₹1 lakh | 2% / 3% / 3% / 2% | 7% / 28% | -17% |
| H-0121 | ₹1 lakh | 0% / 1% / 0% / -2% | 7% / 27% | -16% |
| H-0124 | ₹1 lakh | -1% / -2% / -3% / -4% | 5% / 18% | -2% |
| H-0132 | ₹1 lakh | 7% / 12% / 8% / 29% | 15% / 46% | -17% |
| H-0146 | ₹1 lakh | 22% / 46% / 78% / 133% | 14% / 44% | -22% |

**Do not read the growth as expected returns.** Four reasons:

- Slippage is a flat 2 bps a side at every order size. At 4x the orders grow into lakhs, and
  price impact is not charged.
- These rules were picked because they did well on past data, much of it these same years.
- The test does not model a broker cutting leverage during the day, or refusing a short.
- Brokerage is capped at ₹20 an order, so part of the gain from 1x to 4x on ₹10 lakh is only the
  cheaper large order. On ₹1 lakh the orders are too small for that, and three of the six lose money at 4x.

## Method

- The five cards were committed before any run. Two changes were made before the first run and
  are marked on the cards: the price floor uses the raw previous close, and a QIP filing's first
  three PDF pages count as its text.
- Windows end on 2024-11-29 (H-0395: 2021-08-18). Later data was not read.
- Code: `make event-day-rules DIR=<folder of exports>`. Two runs gave byte-identical results.
- The Mac exports are in `data/cache/claude-transfer/research240/` (`full/` is the complete set).
- The first run crashed on two file layouts and silently read no results or old press-release
  times. Only the file reading was fixed.
- No gate entry and no ledger trial was made.

## Limits

- **Shorting is assumed possible.** No history of which stocks a broker allowed was found.
- **Circuits.** Two H-0391 shorts (PARAS 2021-10-28, DIFFNKG 2024-10-31) had one price all day and
  probably could not have been closed as shown.
- **H-0391**: six new listings had no minute bars. Six allotment dates are estimated (A-196).
- **H-0393**: the cap of ten a day left out 13 changes, in alphabetical order. 129 trades fall on
  only 16 days, so the evidence is thin.
- **H-0394**: about 7% of stock-days had no usable gap, many because a stock was later renamed.
  Results filings are nearly missing for July to December 2022.
- **H-0395**: the control has 130 trades, so that comparison is weak. Before August 2020 the time
  is when NSE received the filing, not when it published it.

## Sources (fetched 2026-12-22, some as stored copies; papers mostly as abstracts)

- Zerodha leverage and square-off: 5x intraday equity, square-off 15:25 for all stocks.
  https://zerodha.com/marketintel/bulletin/249809/latest-intraday-leverages-mis-bo-co
- SEBI anchor investor study, August 2026, 242 IPOs:
  https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1786626639410.pdf, and a summary
  https://taxguru.in/sebi/sebi-study-finds-gradual-anchor-investor-exit-mainboard-ipos.html
- US lock-up expiries (Field and Hanka): https://ideas.repec.org/a/bla/jfinan/v56y2001i2p471-500.html
- Older Indian lock-in study, no effect: https://ideas.repec.org/a/sae/manlab/v36y2011i2p155-174.html
- QIPs 2007 to 2013: https://ideas.repec.org/a/sae/globus/v16y2015i5_supplp155s-174s.html
- Nifty changes 1996 to 2003: https://nsearchives.nseindia.com/content/research/comppaper90.pdf
- Rivals' results (Thomas and Zhang): https://econpapers.repec.org/RePEc:bla:joares:v:46:y:2008:i:4:p:909-940
- Dropped ideas: end-of-day reversal https://academicweb.nd.edu/~zda/EOD.pdf; block trades
  https://www.iima.ac.in/hindi/index.php/node/16507

## Decision

All five cards are rejected. None goes to the gate or to paper, and none is tuned. The older
rules stay at 1x.

**Confidence.** High that none meets the bar. Medium that the unlock effect exists before costs.
Low on every leverage growth figure.

## Open questions

- A cheaper way to trade the unlock (options or futures do not exist on new listings) was not found.
- The six older rules need 4x figures with price impact before anyone relies on them (T-4792).
