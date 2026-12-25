# ADR-268 — One connection to Dhan, for shares and options

**Context.** Operator, 2026-12-25: live trading on Dhan, Zerodha and Angel One for shares and funds, and Dhan for options. Two pieces of work need Dhan orders at once.
**Options.** (a) Dhan's own Python package; (b) a small client of our own, as for Delta.
**Choice.** (b), `broker/dhan.py`. It takes any segment, and `broker/http.py` is now the one place that sends a request, for Delta too.
**Why.** Dhan's package answers a refusal and a lost connection the same way, as `status: failure`. An order whose fate is unknown must be looked up, never sent again, so the two have to differ.
**Cost if wrong.** Field names come from documents (research 302), so a first real order could be refused. It cannot be sent twice.
