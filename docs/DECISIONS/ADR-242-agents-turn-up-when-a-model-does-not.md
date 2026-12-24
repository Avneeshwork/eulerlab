# ADR-242 — Agents turn up when a model does not: a paid backup, tasks that wait, one row per problem

**Context.** Operator, 2026-12-24: "make the agents reliable first" (step 1 of the office plan). In the first half of December, Groq outages left 38 of 148 tasks blocked, the inbox held one data alert 130 times, and paid requests were logged as 0 tokens, so the Rs 1,000 cap (ADR-171) saw nothing.
**Options.** When Groq fails: (a) wait only; (b) other free models; (c) one named paid model inside the cap, then the free ones, then fixed rules, then wait.
**Choice.** (c). `agent_backup: claude-haiku` in `config/llm.yaml`; only the agent runtime uses it, and only while the month's budget lasts. The assistant panel still never falls back to a paid model (ADR-095). A run that reached no model ends with `model_down`, and its task waits 1, 4, 12 then 24 hours; after eight waits in a row it needs you. The same problem is one task and one inbox row, however often it is found; a decision keeps it quiet for 7 days unless it is critical (A-223). `make agents-tidy` clears what already got stuck.
**Why.** An outage says nothing about the work, so it must not end the work. Haiku is the cheapest paid model: about Rs 40 a month at December's use if it answered every request. The cap is only safe once the meter reads Anthropic's token counts, so both ship together.
**Cost if wrong.** Agent requests that go to the backup are kept by Anthropic for up to 30 days (Groq keeps none). Set `agent_backup: null` to turn it off. A wrong wait or quiet time delays a task by hours or hides a repeat for a week; both are constants.

**Not changed.** The cap, the constitution, the gate, and which agents may ask a model. Coding a signal and fixing code still list their own models in order.
