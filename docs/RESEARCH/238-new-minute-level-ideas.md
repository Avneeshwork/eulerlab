# 238 — Five new minute-level ideas for Indian stocks and crypto

**Date:** 2026-12-22 · **Confidence:** high that the four failures fail at these costs; low on the closing-auction dip, which rests on 32 days

**Result first: none of the five passes its pre-registered bar.** One is worth following. Buying a stock that NSE's new closing auction prints 1% below its reference, and selling at 09:20 the next day, made +103.8 bps a trade after costs (174 trades, 81% winners). It fails because 113 of the 174 trades fall on three index-rebalance days, so the t-statistic of the daily means is 1.41 against the 2 the card asks for. The liquidation-flush fade is a real effect on four new coins but too small to pay. The other three have no edge.

## Question

Operator, 2026-12-22: "start researching on new minute level trading strategies on indian stock / crypto". A shortlist of five ideas and a test plan were approved with "go". Rules already tried (research 173 and 231 to 235) were left out.

## Sources (fetched 2026-12-22, most read through a page summariser, some as stored copies)

- Delta Scalper Offer. https://www.delta.exchange/support/solutions/articles/80001172745-scalper-offer. No closing fee when BTCUSD or ETHUSD is closed within 30 minutes, others within 15. The page shows an end date of 2026-11-19; https://www.delta.exchange/fees still advertises it. Whether API orders qualify is not stated (A-188).
- NSE closing auction FAQ, 2026-11. https://nsearchives.nseindia.com/web/mediaattachment/2026-11/FAQs_for_CM_and_FO_FOR_CAS_2.0_20261109152618.pdf. Hours from 2026-12-07, the 3% band.
- Auction distance from the reference: 0.32% in August, 0.27% in September. https://vtrender.com/newsroom/moneycontrol-cas-september-closing-prices/
- US closing auctions: about 85% of the deviation reverses by the next morning. https://aeaweb.org/conference/2021/preliminary/paper/H9T4hef7
- Bitcoin intraday momentum and the 16:00-16:30 New York reversal. https://reading-9.eprints-hosting.org/100181/3/21Sep2021Bitcoin%20Intraday%20Time-Series%20Momentum.R2.pdf
- BTC to altcoin lag. https://link.springer.com/article/10.1007/s10690-026-09589-z
- Rebalance dates: MSCI on 2026-08-31 and the September FTSE reshuffle, https://www.niftytrader.in/markets/nifty-rebalancing-today-bse-600m-inflow/ (which also gives Nifty, 2026-09-29); FTSE on 2026-09-18, https://www.swastika.co.in/blog/infosys-share-price-after-ftse-rejig-inflows-outflows-and-opportunities-for-indi; MSCI on 2026-11-30, https://www.msci.com/downloads/web/msci-com/indexes/quarterly-index-review/insights-from-msci-november-2026-index-review.pdf

**Could not open:** "Asynchronous ADRs" and "ADRs and underlying stock returns: empirical evidence from India". H-0378 rests on logic alone. **Not found:** any study of next-day reversal after NSE's own closing auction.

**Dropped before testing:** fading the previous 15-minute candle on 183 coins (about 1.3 bps a trade, https://arxiv.org/html/2608.21888v1); funding-time trades (the study found covers spreads between exchanges, https://www.mdpi.com/2227-7072/14/5/103); BTC day/night sessions (loses to buy-and-hold in the authors' holdout, https://www.mdpi.com/1911-8074/19/9/692); a Nifty option gap project whose rules are not published (https://github.com/VKHirehalli/trading-research).

## Method

Cards H-0375 to H-0379 were committed before any run. H-0375 and H-0378 were amended after looking at the exported files' price basis, still before any run. Each signal's raw move is compared first with random entries and with cost; only a card that clears both is backtested. `make auction-adr DIR=…` and `make crypto-fast-window DIR=…`; a second run gave byte-identical results. No gate entry and no ledger trial (ADR-231).

Crypto: Binance 1-minute bars stand in for Delta. Check year 2025-12-15 to 2026-12-14, then 2021-10 to 2025-12-14.

## Findings

| Card | Trades or signals | Gross bps | Cost bps | Net bps | Verdict |
|---|---|---|---|---|---|
| N1 closing-auction dip (H-0375) | 174 trades | +130.6 | 26.8 | **+103.8** | FAIL on t (1.41, needs 2); every other check passes |
| N2 flush fade (H-0376), 2021-2025 | 1,804 trades | +9.7 | offer 8.1 / normal 14.0 | +1.6 / −4.3 | FAIL: second half −1.3, −18.3 at 2x normal costs |
| N3 New York close reversal (H-0377), check year | 72 signals | −9.5 | not run | not run | FAIL at the raw move |
| N4 ADR gap (H-0378), 2021-10 to 2024-11 | 2,383 trades | +2.2 | 8.5 | −6.2 | FAIL |
| N5 lagging altcoins (H-0379), check year | 2,471 signals | −0.4 | not run | not run | FAIL at the raw move |

### N1, the closing auction

16,506 stock-nights, 220 stocks, 79 sessions. The move to 09:20 the next day lines up with how far the auction closed from its reference:

| Close against reference | Stock-nights | Move to 09:20, bps |
|---|---|---|
| −1% or lower | 174 | +130.6 |
| −1% to −0.5% | 842 | +50.7 |
| −0.5% to −0.25% | 1,691 | +29.5 |
| −0.25% to 0 | 3,574 | +8.3 |
| 0 to +0.25% | 4,696 | −9.9 |
| +0.25% to +0.5% | 3,223 | −23.4 |
| +0.5% to +1% | 1,847 | −36.2 |
| +1% or higher | 459 | −124.1 |

- Halves: +124.1 and +6.4 bps net. The worst trade lost 346.5 bps. At 2x costs it makes +77.0.
- **Three days carry it:** 2026-08-31 (MSCI, 33 trades), 2026-09-18 (FTSE, 35) and 2026-09-29 (Nifty, 45). Those 113 trades net +134.3 bps with 92% winners. The other 61 trades, on 29 days, net +47.2 (t 1.01). This split was made after seeing the result, so it is a lead and not evidence.
- A bad reference is not the cause. The rebuilt distance is 0.38% in August and 0.34% in September against the published 0.32% and 0.27%, and no dip lies meaningfully beyond the 3% band. The dips closed 152.5 bps under the last continuous price, and most of that was back by 09:20.
- **Not modelled:** whether the order fills in full. A buyer at the limit may get a partial fill when the auction closes at it (22 of the 174 closed within 5 bps of the limit).
- The rebalance on 2026-11-30 could not be tested: the store has no minute bars for any of these stocks on 2026-12-01.

### N2, the flush fade

The raw move at the planned hold is +21.5 bps in the check year (230 signals, t 1.8) and +15.5 in 2021-2025 (2,056 signals, t 2.8), against about zero for random entries. So research 234's BTC finding repeats on ETH, SOL, BNB and XRP. As traded in the check year it made +2.8 bps with the Scalper Offer and −3.1 without. Even with the offer, 2021-2025 is +1.6 bps (t 0.3) with a 75% drawdown. By coin that is ETH −10.6, SOL +10.0, BNB −5.4, XRP +3.5. Picking SOL now would be choosing after the fact.

### N3 and N5

N3 moved on, not back: −9.5 bps at 29 minutes (t −1.1, 72 signals). N5's laggards catch up +1.6 bps in the first minute (t 3.1) and nothing by 14 minutes, so the lag is real but about a fifth of the cheapest cost.

### N4

The stock moves +2.2 bps toward its ADR price from 09:20 to 10:15. No stock gives more than +4.4. By 09:20 the gap has closed.

## Limits

- H-0378 was not run on the last year. Data from 2024-12-01 is its unread holdout, so the plan's "last year first" was not followed for it.
- No minute bars for the auction stocks on 2026-11-25 and 2026-12-01, and none at all for ANANDRATHI, BLUESTARCO and ICICILIFE. 233 stock-days were dropped because the minute and daily prices disagree by over 0.5%.
- The crypto files share 470 missing minutes in 2021 and 2023.
- The auction reference is rebuilt, and its window before 2026-12-07 is inferred (A-189).

## Decision

All five cards are marked rejected. None is retuned. The auction dip can only be judged on new days: a new card, tested forward from 2026-12-07 under the new hours, and the operator decides whether to open that data (T-4781).

## Open questions

- Is the effect only an index-rebalance effect? The February 2027 MSCI review takes effect on 2027-03-01 (https://www.businesstoday.in/markets/trending-stocks/story/msci-india-rejig-nse-sail-among-likely-entrants-waaree-energies-page-face-exclusion-risk-572645-2026-12-11).
- How much size fills at the limit in the auction?
- Is the Scalper Offer active, and does it cover API orders?
