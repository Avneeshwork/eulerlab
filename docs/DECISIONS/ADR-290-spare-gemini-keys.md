# ADR-290: Two spare Gemini keys, used only when Google rejects the key

- **Context:** The operator added two more Gemini keys and asked to use them as backup, or one for each agent (2026-12-27).
- **Options:** (a) go to the next key when the free limit is used up; (b) a key for each agent; (c) go to the next key only when Google says the key is not valid.
- **Choice:** (c), for a key that is invalid, expired or reported as leaked. A used-up limit, a busy server or a blocked project goes to another model, as before. All keys share one daily count and the same privacy filter.
- **Why:** Google limits a project, not a key (ai.google.dev/gemini-api/docs/rate-limits), and its API terms, section 2(d), forbid getting around a limit (developers.google.com/terms). Both fetched 2026-12-27. (a) and (b) add nothing in one project and break the terms across several. More requests need billing on one project.
- **Cost if wrong:** none in requests. Losing the Google project would take the chat and most agents with it.
- **Asked again:** the operator said the keys are from three separate accounts and wanted them in parallel. That is the case the terms forbid, so it was not built. Instead the research desks join `hard_agents`, so that Helium's 20 free requests are all used.
- **Also:** `chat_first` asks `gemini-lite` first. `gemini-flash` failed all 24 times on 25 and 26 December.
