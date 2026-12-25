# ADR-268: agents carry on with the second free model, and tokens a day are shared too

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** Operator, 2026-12-25: "many agents work are hampering ... make the whole thing intelligent and reliable". An agent that uses tools stopped at the paid backup, which has no credit, and never asked the free models. A job refused halfway began again. The share kept for the operator counted requests, but Groq's 200,000 tokens a day run out first, at some 65 requests.
- **Options:** wait and try later; pay for every request; use both free models fully first.
- **Choice:** the last. A tool loop refused halfway sends the same thread to the next free model on the same host (`chat.carrying_on`). If that fails, the question is asked again of the backup, then of each free model (`runtime.with_backup`). Agents stop at 70% of a model's requests or tokens, whichever comes first, and that no longer switches the model off for the operator. A scheduled run that found no model is run again once by the watchdog, for the agents it may re-run.
- **Why:** free, no new company sees the data, and a normal day's agent work (25 requests, 97,000 tokens at most in December) fits in the share of one model.
- **Cost if wrong:** the smaller model finishes some jobs and its cards are weaker; the run's notes name the model.
