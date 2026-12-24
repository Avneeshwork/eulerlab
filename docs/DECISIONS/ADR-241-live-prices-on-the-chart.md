# ADR-241 — Live prices on the chart: Angel One, Delta Exchange and Dhan, inside the API process

**Context.** Operator, 2026-12-24: manual trading needs a live chart without lag; then "use angle one live feed and then delta exchange crypto and options live feed from dhan". The chart read stored bars only.
**Options.** (a) A separate feed process with Redis or a queue between; (b) feed threads inside the workbench API; (c) the browser connects to each broker itself.
**Choice.** (b). One socket per venue however many charts are open (`live/hub.py`), our own socket code for all three (`live/feeds.py`), server-sent events to the browser (`/api/live/stream`), and the venue's own candles laid over ours a few seconds after each closes. The package has no way to send an order.
**Why.** One operator, one machine: a second process adds a thing to start and watch and saves nothing measured. (c) would put broker logins in the page. Server-sent events are one-way HTTP, so the existing login check covers them; it does not cover WebSockets. Angel's own package turns certificate checks off, so it is not used for the socket.
**Cost if wrong.** Reloading the API drops the prices for a few seconds; the page reconnects and refills the gap. If a feed ever slows the API, `Hub` can move to its own process behind the same route.

**Rules that follow.** A late or broken feed greys the chart and says why; it never looks like a quiet market. A refused login is retried after 30 s, 2 min and 10 min, because repeated wrong logins can lock an account. The Dhan token is never renewed here, because renewing cancels the one the options download uses.

**Without the `angel` extra** (as in CI), the socket package is missing. Logins are checked before it is loaded, so a wrong or missing login is still named, and the chart then says the package is missing.
