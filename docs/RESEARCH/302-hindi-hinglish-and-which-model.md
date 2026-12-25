# 302 — Which model setup is reliable, affordable and good at Hindi and Hinglish?

**Date:** 2026-12-25 · **Confidence:** high for prices, medium for Hindi, low for Hinglish.

## Question

What should answer the chat and the agents, at what monthly cost, and how well does each handle Hindi and Hinglish?

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Claude API pricing | https://platform.claude.com/docs/en/about-claude/pricing | 2026-12-25 | Primary |
| Claude multilingual support | https://platform.claude.com/docs/en/build-with-claude/multilingual-support | 2026-12-25 | Primary |
| gpt-oss model card, MMMLU table | https://arxiv.org/html/2508.10925v1 | 2026-12-25 | Primary |
| Groq rate limits | https://console.groq.com/docs/rate-limits | 2026-12-25 | Primary |
| Hinglish tool-calling test | https://github.com/venumadhav7484/hinglish-toolbench | 2026-12-25 | Secondary |
| Indi-RomCoM, mixed Indian languages in Roman letters | https://arxiv.org/pdf/2606.30790 | 2026-12-25 | Secondary |
| `llm_usage.jsonl`, `llm_traces`, agent runs, operator's Mac | (measured) | 2026-12-25 | Measured |

All pages were read through a summariser.

## Findings

1. **No agent has run on schedule since 15 December.** 15 of the 16 job files on the Mac are not loaded. None is switched off for good, and none of the notes says who unloaded them. This is the main reason the agents' work stands still.
2. **Before that, 9 of 12 engineering runs from 10 to 15 December failed:** Claude had no credit, and the request was too long for Groq. The errors came from outages queued as code faults, which ADR-242 stopped.
3. **Claude still has no credit** (one Haiku request refused, 25 December, 23:28 IST).
4. **Hindi, gpt-oss:** 74.2% at low effort to 82.2% at high for the 120b, 70.2% to 78.8% for the 20b, on school-type questions. Level with their average over languages.
5. **Hindi, Claude:** Haiku 5.5 keeps 96.6% of its English score, Sonnet 5.6 98.8%, Opus 5.6 99.2%, all at the highest effort. This compares languages within a model, so it cannot be set against finding 4.
6. **Hinglish tool use:** Haiku 5.5 96.7%, Sonnet 5.5 98.3%, Opus 5.5 100%, over 60 scenarios written by Claude and not yet checked by native speakers.
7. **Mixing languages in Roman letters costs even strong models** about 7 points (Opus 4.6 68.7 to 61.2, averaged over four Indian languages).
8. **Cost**, from 15 November to 15 December: the agents read 1.67 million tokens and wrote 0.43 million, the autopilot's not recorded. On Haiku that is $0.38 a month. Chat at 30 questions a day, three requests each of 3,000 tokens in and 200 out, is about $1.10 a month on Haiku and $21 on Sonnet.

## Not found

- Any Hinglish test of gpt-oss-120b or gpt-oss-20b.
- Groq's paid limits: its page shows one set of numbers for both plans.

## Decision

Proposed to the operator: Haiku 5.5 first for chat and agents, the two free Groq models behind it. It waits for Claude credit and their choice (T-4934). Until then the free models carry on (ADR-268).
