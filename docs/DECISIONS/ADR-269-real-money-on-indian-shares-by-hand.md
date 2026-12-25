# ADR-269 — Real money on NSE shares and funds by hand, at Dhan, Zerodha and Angel One

**Context.** Operator, 2026-12-25: "also setup live trade on dhan/ zerodha and angle one for stocks/ etf". Paper and real must both be there; no loss limit may be preset, only offered. None of the three has a practice account that fills like the exchange (research 302).
**Options.** (a) A book for each broker; (b) one book with a small part per broker; (c) the brokers' own stop-and-target orders (Dhan's Super Order, Zerodha's GTT), which all differ and which Angel One lacks for a same-day trade.
**Choice.** (b). `manual/real.py` holds what Delta's book and the share book both do: the typed phrase until midnight, two presses, the operator's limits, the kill switch. `manual/shares.py` is the share book, `broker/shares.py` says the three brokers one way. Real money is off, and needs `make broker-check` first, which only reads.
- **The broker holds the stop; the workbench watches the target** and sells at it, after the stop is confirmed cancelled. So at most one order that can close a position waits at a time. A target needs the workbench running. Both end with the day.
- A stop is sized only when the broker's orders and positions agree, because a stop sent on an old position could open a trade the other way.
- "Close everything" and `make broker-stop` close same-day trades and never sell delivery shares.
- The loss limit counts what was opened today, after charges, not what older shares do.
- An order of an earlier day whose fate was never learned no longer holds up new ones: these brokers' orders end with the day, and the positions show what it did.
**Why.** One set of rules, tested once against all three. The dangers here are a double sale and a lost answer, and both are closed in one place.
**Cost if wrong.** A field read wrongly shows as a refusal, or as shares missing from the page. The first order at each broker is therefore one share, by the operator, with the broker's app open (`docs/RUNBOOKS/share-real-money.md`). A lasting stop for delivery shares is not built (T-4943).
