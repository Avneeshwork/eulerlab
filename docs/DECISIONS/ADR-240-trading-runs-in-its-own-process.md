# ADR-240 — Trading runs in its own process

**Context.** The live book was a thread in the API server: restarting the workbench stopped it, it woke every 20 seconds, and it logged in to Angel on every step.
**Options.** (a) Keep the thread, tick faster; (b) a process of its own, polling; (c) the same with Angel's live price and order stream.
**Choice.** (b): `deploy/live_trader.py`, `make live-trader`, the `trader` service in docker. It keeps one login, steps every second while a book is armed for today, and does its slow lookups before 09:20. A file lock allows one owner of the book. Deploy is refused when it is not running; Kill makes it close the book, or closes it from the API when no trader runs.
**Why.** The strategies trade at fixed times, so about a second is enough; a stream adds reconnect and gap handling for no measured gain. Revisit when a rule needs faster exits than its broker stop gives.
**Cost if wrong.** An exit starts a second or two later than a stream would allow.
