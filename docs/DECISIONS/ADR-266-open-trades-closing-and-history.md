# ADR-266 — Open trades, closing and history at the foot of the Trade page

**Context.** Operator, 2026-12-25: "think proper about how to show live trade where to keep history and order closing and other feature take reference and do".
**Options.** (a) One list of the day's orders, as before; (b) four lists, as TradingView and Bybit have: open trades, waiting orders, closed trades, all orders.
**Choice.** (b), with Delta's own 25, 50, 75 and 100% close, at the market or at a price (research 300).
**Why.** The questions differ: how am I doing, what may still happen, what did I make, and what did I send.
**Cost if wrong.** A screen to change. The paper history is worked out from the order journal, so nothing is lost.

**Rules that follow.**

- A closed trade is one closing order. A trade closed in two parts is two rows, each with its share of the fee for getting in.
- The result is after charges of both ends, and after funding on paper. Delta lists funding by payment, not by trade, so its rows leave it out and the page says so.
- Paper history comes from the journal. Demo and real history comes from Delta's own order history; no copy of ours can disagree with it.
- Our limit close waits until filled. Delta's fills at once or cancels.
- With real money, Close asks for a second press. Close everything asks in all three.
- There is no Reverse button: it would open a new trade with the press that closes one.
