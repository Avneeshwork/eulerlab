# ADR-233 — Test scalps where the fee is lowest: Delta gold, silver and US-stock contracts

**Context.** Research 231 to 239 found small real moves on coins that cost more to trade than they earn. Delta charges 0.01% a side on gold and silver and 0.02% on US-stock contracts, against 0.05% on BTC.
**Options.** (a) More price rules on BTC; (b) six pre-registered cards on the low-fee contracts; (c) buy order-book data.
**Choice.** (b): `strategies/studies/low_fee_scalps.py`, Binance prices for length and Delta candles for the pair. Raw move against cost and a random control first, t of 2.6 on day or weekend means. The archive reader moved into `land` and `read_bars` in `crypto_flush_versions.py`, shared by both studies. No gate entry, no ledger trial, as in ADR-231.
**Why.** It attacks the cause of the earlier failures, the fee, and needs only free data.
**Cost if wrong.** Research 240: all six fail, so nothing is at stake. Binance's 2026 metal and stock minutes are now read for these rules.
