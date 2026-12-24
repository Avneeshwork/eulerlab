# ADR-245 — One office with everyone in it, and agents that answer

**Context.** Operator, 2026-12-24, on the first office (ADR-243): "design it better like full office setup under which all are there and option to interact with them". The first version was cards in boxes, a desk without a run was empty, and a note was the only way to talk: the agent read it but never answered.
**Options.** The picture: (a) a 3D engine in the browser; (b) an isometric drawing in plain SVG. The answer: (a) the shared assistant answers for everyone; (b) each desk's own model answers from that desk's records; (c) text written by code only.
**Choice.** (b), and (b) with (c) behind it. `OfficeScene.tsx` draws one floor with rooms, desks and people, with no new dependency. `agents/talk.py` gives the desk's records to its model and offers it no tool. An answer with a figure the records do not hold is thrown away, and an account written by code takes its place and says so.
**Why.** The figures are checked, so a chat cannot invent a result. A chat starts nothing, so it needs no new permission. It has its own allowance of 60 questions a day (A-225), so talking does not use up a desk's work.
**Cost if wrong.** An answer without a figure can still be wrong in words. Each paid answer costs a little of the month's budget and stops when the budget does.

**Changes ADR-243.** That record said a person sits at a desk only while a run is open. Now every built agent is always at its desk. Only a real open run lights the screen and moves the hands; the badge and the words give the state. A seat nobody has built yet stays empty.
