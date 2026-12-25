# 298 — Which AI models, at what cost, and is any strong one free?

**Date:** 2026-12-25 · **Confidence:** high for prices and terms, low for Gemini's daily limit.

## Question

How do the agents keep working when one provider's credit or free allowance ends, and is there a free model close to Claude Opus?

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Claude API pricing | https://platform.claude.com/docs/en/about-claude/pricing | 2026-12-25 | Primary |
| API credits for Claude plans | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers | 2026-12-25 | Primary |
| Paying for the Claude API | https://support.claude.com/en/articles/8977456-how-do-i-pay-for-my-claude-api-usage | 2026-12-25 | Primary |
| Groq models and rate limits | https://console.groq.com/docs/models and https://console.groq.com/docs/rate-limits | 2026-12-25 | Primary |
| Gemini API pricing | https://aistudio.google.com/docs/pricing | 2026-12-25 | Primary |
| Gemini API terms | https://ai.google.dev/gemini-api/terms | 2026-12-25 | Primary |
| Free limits measured on older Flash models | https://dev.to/romeroyang/geminis-free-tier-measured-20-requests-a-day-and-google-no-longer-publishes-the-number-4gf2 | 2026-12-25 | Secondary |
| Helium against Opus 5.5 | https://dev.to/aleksei_aleinikov/gemini-helium-explained-opus-55-score-at-31-of-the-cost-thinking-levels-and-the-api-traps-2043 | 2026-12-25 | Secondary |
| Helium against Opus 5.6 | https://neuraltrust.ai/blog/claude-opus-5-6-vs-gemini-helium | 2026-12-25 | Secondary |
| `llm_usage.jsonl` and `llm_traces`, operator's Mac | (measured) | 2026-12-25 | Measured |

All pages were read through a summariser.

## Findings

1. **Credit was not the main failure.** From 19 November, 267 of 1,015 model requests failed: 151 had no connection, 52 had no Claude credit, 37 were too large for Groq, 27 were quota, timeouts or broken answers. Most of the 151 were before 5 December.
2. **Haiku is cheap enough to be everyone's backup.** December's use (392 requests in 15 days) would cost roughly Rs 50 to 100 a month on Haiku 5.5 at $0.10 / $0.50. Every agent at its full daily limit: roughly Rs 700.
3. **Sonnet for the idea writer alone is roughly Rs 800 a month or more**, from the size of its 43 recorded requests. Those were logged as 0 tokens, so this is an estimate.
4. **Claude Max and Ultra plans include $100 and $200 of API credit a month**; Pro does not. Bought credit lasts a year.
5. **Gemini Helium (`gemini-helium`) is free of charge on the free tier.** Its content is used to improve Google's products, people may review it, and the terms say not to send confidential information.
6. It is reported level with Opus 5.5 on one general index and behind Opus 5.6 on coding and agent tests. The second set is the companies' own numbers.
7. The operator's key works: one short question on 2026-12-25 was answered in 17.7 seconds. The reply counts hidden thinking only in `total_tokens`.
8. Groq's two pages disagree about its paid plan: one lists 100 requests a day as the Developer plan's base, the other 250,000 tokens a minute. Not resolved, so paying Groq is not recommended.

## Not found

- Helium's free daily limit. Google shows it only in AI Studio, and no response header carries it.

## Decision

ADR-264.

## Open questions

- Does a card drafted from Helium's notes come out better than one from Groq reading 16,000 characters? Compare after two weeks of runs (T-4919).
