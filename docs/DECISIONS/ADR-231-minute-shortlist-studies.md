# ADR-231 — Five minute-level ideas as two stand-alone studies, raw move before backtest

**Context.** Operator, 2026-12-22: research new minute-level strategies for Indian stocks and crypto; a shortlist and test plan were approved with "go". The ideas need things the intraday frame lacks: the closing auction, US prices, and several coins at once.
**Options.** (a) Add them to the intraday strategy registry and gate them; (b) two separate studies on exported CSV files, each measuring the raw move against random entries and cost first; (c) wait for more auction history.
**Choice.** (b): `strategies/studies/auction_and_adr.py` (`make auction-adr`) and `strategies/studies/crypto_fast_window.py` (`make crypto-fast-window`), reusing the minute walk in `crypto_scalp.py`. No gate entry, no ledger trial, as in ADR-230. Crypto is reported with and without Delta's Scalper Offer (A-188). Holdouts stay unread: H-0375 from 2026-12-07, H-0378 from 2024-12-01.
**Why.** Most ideas die at the raw move, and that check is cheap. A card that has not passed its own bar has no business in the registry.
**Cost if wrong.** A second home for research rules. If one is ever to be traded, it must be rebuilt behind the `Strategy` interface and gated. Research 238: all five fail, so nothing is at stake yet.
