# ADR-265 — Real crypto orders by hand: a separate book on the Delta account, off until switched on

**Context.** The operator wants paper and real trading on the same Trade page (2026-12-25), with Delta's own leverage and with stops, targets and limits only he sets (ADR-261, ADR-262).
**Options.** (a) Point the paper book at a real broker; (b) a book of its own whose positions, orders and balance are Delta's answers, used for both Delta's demo account and the real one.
**Choice.** (b), `manual/account.py`. The paper book works out what it holds from its own fills. With real money the broker must be the source of truth.
**Why.** One code path for demo and real means the demo test exercises what will trade.
**Cost if wrong.** Real losses. So: off by default, and the guards below.

- **The switch.** The operator types `REAL MONEY`. It lasts until Indian midnight, is kept in memory only, and ends with a restart or when his loss limit is reached. Off, nothing new opens and a waiting entry cannot be moved to another price; close, cancel and moving a stop still work. An order already waiting at Delta stays there. Choosing Real money on the page reads the account with the key, on or off.
- **It cannot be switched on** without both keys, a clear kill switch, room on the disk, and a passed `make delta-demo-check`. Switching on also puts the Delta account on isolated margin; the page says so.
- **Two presses to open.** The server works out worth, margin, liquidation and worst loss; the second press spends a pass that fits only that order and lasts a minute. A market order never pays more than was shown. Closing takes one press and is always reduce-only.
- **Agents and strategies cannot** switch it on or place an order (`constitution.refuse_agents`).
- **A lost answer** leaves the order `UNKNOWN`. It is looked up by our own number, never sent again, and new orders wait until it is known.
- **Keys.** Each account ties one address to its own key names. Redirects are refused.
- **The kill switch** cancels waiting entries, switches real money off and leaves positions with their stops. It has a button on the page; clearing it stays in the terminal.
- **Emergency stop.** `make delta-stop`, a separate program with its own key. It closes everything in the account, whoever opened it.
- **Not used:** Delta's `heartbeat` orders, which would cancel stops when we go quiet.
- **Refused for now:** options, orders above Delta's flat margin limit, and turning a position round in one order.
