# ADR-249 — Paper orders from the chart: the live order manager, a paper exchange behind it, and a book of its own

**Context.** Operator, 2026-12-24: trade directly from the chart. Step 3 of the plan is paper only. Real orders (step 5) must later take the same path.
**Options.** (a) A light simulator in the browser; (b) the paper desk the strategies use, which fills whole orders at a given price; (c) the live pilot's order manager (`OMS`, ADR-238) with a new paper exchange behind it that keeps resting orders.
**Choice.** (c). `manual/exchange.py` is a broker adapter; `manual/book.py` keeps what each order is for and follows prices on the server.
**Why.** One order path, one journal format, one kill switch: step 5 swaps the adapter. On the server, a stop still works with the page closed.
**Cost if wrong.** Files under `data/manual/` only. No strategy, gate or live book reads them.

**Fill rules, never better than a real order could get.**

- An order that meets the other side takes the bids or offers shown, best first, up to its limit. The rest waits.
- A waiting order fills at its own price, and only when the other side reaches it or a trade prints **beyond** it. A trade exactly at the price does not count: our place in the queue is unknown.
- A stop wakes on a new trade at its trigger, then takes what is shown. A jump fills at the worse price. Past its own limit (`stop_slack_bps`) it is priced again, as the pilot does.
- "Now" is a limit with a cap past the best price, never a market order.

**Rules that follow.**

- One stop and one target cover a whole position and follow its size; when one fills the other goes. No closing order can open a position.
- New orders need a price under ten seconds old, an open market, a clear kill switch and room under the day's loss limit. Closing needs none of these; with late prices it waits for the first one.
- The book has its own daily loss limit (`config/manual_trading.yaml`), counting open positions and charges. Reaching it cancels waiting entries. It does not close positions, and never trips the shared kill switch.
- Dragging an order is a cancel and a new one. A press carries a ticket, so a request sent twice is one order.
- Intraday shares and expiring options close themselves at 15:25. A share or option order ends with the day; a stop or target does not.
- One process runs the book, held by a file lock. `EULERLAB_MANUAL=0` turns it off.
