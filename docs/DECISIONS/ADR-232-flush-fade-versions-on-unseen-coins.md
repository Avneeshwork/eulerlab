# ADR-232 — Judge new flush-fade versions once, on coins the rule has not seen

**Context.** The operator asked to work more on H-0376's flush fade, with leverage. That card failed on ETH, SOL, BNB and XRP, whose results are known. A failed rule may not be tuned and resubmitted.
**Options.** (a) Tune on the same coins; (b) three new cards, each changing one thing, judged once on six unseen coins; (c) forward paper only.
**Choice.** (b): `strategies/studies/crypto_flush_versions.py`, Binance USDT-M futures minutes and open interest from data.binance.vision. t from daily means must reach 2.4, because three cards run at once. Leverage is shown only for a card that pays at normal fees, on isolated margin with liquidation. No gate entry, no ledger trial, as in ADR-231.
**Why.** Unseen coins are the only quick test that the search has not already used up. The daily t matters because coins flush together.
**Cost if wrong.** The six coins are now spent for this idea. They share their crash days with the first four, so they are weaker evidence than new days would be.
**Addendum (2026-12-22).** The operator chose one last test, H-0383: buy crashes only, on the 20 most traded unused coins of November 2021. Ranking before the window keeps later delisted coins in. It failed, and the idea is closed.
