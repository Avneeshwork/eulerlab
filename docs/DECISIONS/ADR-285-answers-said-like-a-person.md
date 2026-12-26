# ADR-285 — Answers said like a person, and speech heard in any language

- **Context:** The operator, 2026-12-26: "speaking like a bot with just numbers without making much sense... it should answer in human way... and it should auto select language". Answers written for a screen were read aloud, and the microphone heard only the language picked on a button.
- **Options:** (a) stricter instructions only; (b) a hosted voice that hears and speaks; (c) instructions, a check that has a stiff answer said again, and Whisper at Groq for hearing.
- **Choice:** (c). `assistant/spoken.py` words the answer: the meaning first, at most three figures, in the language asked in. Code checks that no figure changed. `assistant/ear.py` hears any language. The voice that reads stays on this computer.
- **The operator's own pages, the same day** ("i have also added many written documents for each agent"): the market brief and stock research now get the `docs/METRICS` pages on the figures they write about (`Context.reading`), and the playbook, reading list and events are searchable.
- **Why:** Groq already sees account questions and keeps nothing. A hosted voice would hear every answer. The instructions already said "short and plain", and long lists of figures still came back (research 314).
- **Cost if wrong:** One more free request for some answers, about a second. After 200 spoken questions in a day the browser's own ear is used. Remove the `/hear` route to go back.
