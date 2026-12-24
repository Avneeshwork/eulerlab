# ADR-239 — The live book goes through the order manager, with a stop at the broker

**Context.** The live book called the send layer directly and wrote nothing until every order was done, so a crash mid-entry lost the position. The kill switch's limits were never evaluated. A dead process left positions with no exit (issue #125).
**Options.** (a) Patch the book's own files; (b) use the order manager (`oms/oms.py`) and its journal, already crash-tested on paper.
**Choice.** (b). `deploy/live_desk.py` wraps it; the live journal is its own file (`live_money/orders.jsonl`). What is held is rebuilt from the journal and capped by the broker's positions. Each fill gets a stop-limit at the broker where that name alone would lose the day's cap, at most 10% away. A position whose stop is refused is closed at once. Every watch checks `KillSwitch.check` as well as the loss cap.
**Why.** One order path for paper and live. The stop works when this program does not.
**Cost if wrong.** A stop-limit can be jumped by a gap of more than 1% past its trigger; then only the broker's 15:12 square-off is left.
