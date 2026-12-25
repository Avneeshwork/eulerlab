# ADR-261 — Paper crypto trades with Delta's own leverage, margin, funding and liquidation

**Context.** Operator, 2026-12-25: test crypto on the Trade page "with other options like leverage"; "real money and paper trade need both option"; "leverage should be same as in delta exchange copy them and i will set tp/sl you will not".
**Options.** (a) Our own leverage limit and a required stop; (b) Delta's choices and maximum for each coin, read from its product list, and no stop or target unless the operator sets one.
**Choice.** (b), as asked. Isolated margin only.
**Why.** Paper is worth little if it survives what Delta would have closed. Terms come from Delta's list once a day, so nothing is hardcoded.
**Cost if wrong.** Files under `data/manual/` only. No real order can be sent.

**Rules that follow.**

- A new coin starts at 1x; after that the page remembers the leverage last used on it. Delta's own screen starts at the maximum. We do not copy that.
- Margin is value divided by leverage. It and the fee must fit in the free part of the paper wallet (`crypto_money`). Waiting orders hold margin too. Profit not yet taken does not count, as at Delta.
- Delta closes a position when its **fair** (mark) price reaches average entry x (1 - 1/leverage + maintenance share), mirrored for a short. A lone wild trade does not. The loss never passes the margin.
- Funding is booked at Delta's published rate for each funding time, on what the journal says was held then, including times the workbench was off.
- Above `max_leverage_notional` Delta asks for more margin. The book refuses such an order rather than guess.
- A stop beyond the liquidation price is allowed; the ticket says Delta would close first.
