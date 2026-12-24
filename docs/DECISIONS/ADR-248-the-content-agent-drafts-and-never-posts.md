# ADR-248 — The content agent drafts and never posts

**Context.** Operator, 2026-12-24: "make one marketing and content creation agent". A wrong number on a screen is a bug; a wrong line in public can break SEBI's rules for unregistered people (research 292) or give away which rules work.
**Options.** (a) An agent that writes about markets and posts by itself; (b) one that drafts from anything a model knows; (c) one that drafts only from this project's own documents, is checked by code, and leaves posting to the operator.
**Choice.** (c). One draft each weekday by a week plan, or on a topic you give. `content_desk` cuts stories from the metric pages, HISTORY, research notes and decisions; `content_rules` refuses advice, promises, performance figures, stock names, private things and numbers not in the source. A model gets two tries, then a fixed template writes it.
**Why.** The project's records are true, already written and unlike anyone else's. A check in code cannot be talked round. With no account and no send function, a mistake stops at your desk.
**Cost if wrong.** Dull or too careful drafts. Loosen a pattern in `content_rules.py`, or switch the agent off; nothing else reads its output.

Free: it uses Groq like the other desks. A story that names a promoted hypothesis is never told. The rules are patterns, so they miss clever wording: the operator's reading is the last check, not a formality.
