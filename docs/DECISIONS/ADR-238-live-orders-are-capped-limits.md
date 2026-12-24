# ADR-238 — Live orders are limits just past the touch, never market orders

**Context.** Both live adapters sent plain market orders. Angel One bans them for algos since 1 April 2026 and Kite rejects them without price protection (research 293), so the first real order would have been refused.
**Options.** (a) Rest at the touch and wait; (b) a limit a few basis points past the touch; (c) Kite's market protection, which Angel lacks.
**Choice.** (b). `oms/limit_price.py` prices it; caps are in `config/execution.yaml` (entry 20 bps, exits 50 bps growing to 200, A-217). No price means no order, in both adapters. Tick sizes come from Angel's instrument list, and a name whose quotes do not fit its tick is not traded (A-218).
**Why.** It fills like a market order in a normal book and stops at the cap in a bad one. One rule for every broker.
**Cost if wrong.** Too tight a cap misses entries (no loss); an exit retries wider every few seconds, and a book with no price inside 200 bps stays open until one appears.
