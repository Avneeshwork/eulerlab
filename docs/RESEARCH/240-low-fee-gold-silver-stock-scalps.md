# 240 — Six scalping rules on Delta's low-fee gold, silver and US-stock contracts

**Date:** 2026-12-22 · **Confidence:** high that none pays as written; medium that the hour-open move on silver is real

**Result first: all six fail.** The lower fee helps, but the edges shrink with it. The closest is the hour-open follow on gold and silver: +6.0 bps a trade before costs, clearly above random entries, against 6.4 bps of cost. Following gold's weekend move lost money; it reversed instead in every year but 2026.

## Question

Operator, 2026-12-22: "research other scalping strategy". A shortlist built on Delta's cheapest contracts was approved with "go". The shortlist had five ideas; the fourth became two cards.

## Sources (fetched 2026-12-22; pages mostly read through a summariser)

- Fees, spreads and history: Delta's public API, https://api.india.delta.exchange/v2/products, `/v2/tickers`, `/v2/history/candles`. Gold and silver 0.01% a side, US-stock contracts 0.02%, BTC 0.05% taker, all plus 18% GST. Second source: https://perpscale.com/delta-exchange-contract-specifications
- Prices: https://data.binance.vision (futures XAUUSDT, XAGUSDT and 32 US stocks and ETFs; spot PAXGUSDT).
- Weekend moves in stock contracts: Gao, Li and Yuan, abstract only, https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7543402
- Weekend gold: https://news.bitcoin.com/weekend-crypto-perps-are-signal-not-noise-binance-research-finds/
- Gold around the clock: https://research-api.cbs.dk/ws/portalfiles/portal/59803241/651553_Thesis_Contract_13383.pdf
- Gold and silver intraday momentum in Shanghai (1 to 2 bps, not tested): https://acfr.aut.ac.nz/__data/assets/pdf_file/0008/686816/4a-Z-Ivy-Zhou.pdf
- Order flow, 3-second horizon (not usable on minute bars): https://arxiv.org/html/2602.00776v1
- New listings: https://github.com/jhonnyisaacc/listing-pump-study and https://github.com/Analysis-King/NexusTrade/pull/19

**Could not open:** two SSRN papers on order-flow imbalance; ScienceDirect papers on Bitcoin option expiry and on the New York fixing.

## Cost against movement

Delta fees with GST plus the spread at 23:08 IST; moves are Binance futures, September to November 2026.

| Contract | Round trip, bps | Mean 5-minute move, bps |
|---|---|---|
| Gold XAUTUSD | 2.4 | 4.4 |
| Tesla | 6.0 | 7.4 |
| Silver SLVONUSD | 7.7 | 8.1 |
| BTCUSD | 11.9 | 8.4 |

## Method

Cards H-0384 to H-0389 were committed before any signal was looked at. `strategies/studies/low_fee_scalps.py`, `make low-fee-scalps DIR=…`. The raw move must beat cost and a random control; then net, halves, 2x costs and a t of 2.6 on day or weekend means, because six cards ran at once. Slippage is a guess from one spread snapshot (A-193). A second run was byte-identical.

## Findings

| Card | Trades | Gross bps | Random | Cost bps | Net bps | t of clusters |
|---|---|---|---|---|---|---|
| L1 stock weekend fade (H-0384) | 368 on 31 weekends | +17.3 | +16.1 | 12.4 | +4.8 | 0.29 |
| L2 gold pair (H-0385) | 161 | +4.5 | 0.0 | 7.4 | −2.9 | −5.71 |
| L3 gold weekend follow (H-0386) | 124 | −15.0 | +0.8 | 3.5 | −18.5 | −3.46 |
| L4 hour open, metals (H-0387) | 966 | +6.0 | 0.0 | 6.4 | −0.4 | 0.96 |
| L5 flush fade, metals (H-0388) | 620 | +5.5 | +0.1 | 6.6 | −1.0 | −0.14 |
| L6 gold night hold (H-0389) | 1,638 | +1.7 | +0.9 | 4.4 | −2.7 | −1.79 |

- **L1** has no edge of its own: the same trades on random other weekends made as much. Its halves are −105.0 and +44.7 bps, and one trade lost 21.8%. With 10% of the balance a trade, Rs 100 becomes 102 at 1x (worst fall −12%) and 68 at 10x (−70%).
- **L2**: the gap does close, but by 4.5 bps, and two legs cost 7.4.
- **L3**: the reopening undid the weekend move in 2020 to 2025 (−6 to −36 bps a year) and extended it in 2026 (+10). The opposite trade was not a card, and it would have failed in the latest year.
- **L4** (looked at after the run): silver +9.5 bps gross (456 trades, t of daily means 2.7), gold +2.9 (510, t 1.9). The rule found on BTC in research 235 repeats on two other assets. Silver's cost is 8.4 bps, mostly spread, and its second half fell to +2.9 gross.
- **L5** repeats the small bounce of research 239, again below cost. Its card said it is not to be retried.

## Limits

- Binance stands in for Delta except in L2. Delta's silver and stock contracts trade far less.
- Metals and stock contracts have about a year of data or less. PAXG spot was thin before 2024: a third of sampled minutes had no trade in 2022 and 2023.
- Spreads were seen at two moments only, seven minutes apart, at night in India.

## Decision

All six are rejected and none is retuned. Across BTC, altcoins, gold and silver the same picture returns: small moves are predictable, by about as much as it costs to trade them. Another round of price rules on minute bars is unlikely to change that. The open lead with a margin over its cost is still the closing-auction dip (T-4781).

## Open questions

- Would silver's hour-open move pay if the entry earned the spread with a limit order? Delta charges the same fee either way, so only the 5 bps spread is at stake. That needs recorded Delta quotes first (T-4786).
