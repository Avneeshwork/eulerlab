# ADR-243 — The office: one drawn view from the records, and controls kept in a file

**Context.** Operator, 2026-12-24: "develop ai agent framework properly and design ui like office and all actions i can take" (steps 2 and 3 of the office plan). The AI page listed agents; nothing could stop one between steps, talk to it while it worked, or take its task.
**Options.** The picture: (a) agents report to a new live service; (b) draw it from the records they already write. The controls: (a) switches in the API's memory; (b) an append-only file every run reads at its next step.
**Choice.** (b) and (b). `agents/office.py` is one read-only function that builds the whole office at any moment, so live and replay are the same code. `agents/controls.py` keeps pause, notes, today's rules and stop-all in `data/agents/controls.jsonl`, and each is also a line in the hash-chained log. A paused run waits before its next step, ends as `paused` after 30 minutes, and the next run of the same work reuses the answers already paid for.
**Why.** Agents run in the API, in launchd jobs and in a terminal; only a file reaches all three. A picture built from the records cannot show work that did not happen. A person sits at a desk only while a run is open, and a folder crosses the floor only for a recorded hand-off.
**Cost if wrong.** A pause takes effect at the next step, so a long step (one idea lab backtest) runs to its end first. A stretch marked `unbroken` (the autopilot's write and pre-registration) finishes before a pause. The 30 minutes is a guess (A-224).

**Not changed.** Controls can only narrow: a rule for today is applied with `min`, and ends at midnight IST. Nothing here reaches the gate, the mandate, an order or a kill switch. Lifting your stop does not lift the guardian's halt.
