# 303: Can Gemini search the web for us, free?

**Date:** 2026-12-25 · **Confidence:** high for this key today, medium for the limits.

## Question

The operator wants Gemini to "collect information and answer better if no direct answer available". Can the free key use Google Search inside the API, and what may be done with its answers?

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Gemini API pricing | https://aistudio.google.com/docs/pricing | 2026-12-25 | Primary, read through a summariser |
| Google Search tool | https://ai.google.dev/gemini-api/docs/generate-content/google-search | 2026-12-25 (copy of 2026-11-01) | Primary, same |
| Terms, version of 25 September 2025 | https://ai.google.dev/gemini-api/terms-archive/terms_09_25_25 | 2026-12-25 (copy of 2026-10-30) | Primary, same. Not the current version |
| One request each, operator's Mac | (measured) | 2026-12-25 | Measured |

## Findings

1. **No, not on this key.** Pricing says search is "Not available" on the free tier for `gemini-helium` and `gemini-3.8-flash`. On the Mac both answered 429 with the search tool, though Helium answered a plain question.
2. The page still lists 500 free searches a day for `gemini-2.5-flash-lite`. On this key it answers 404, "no longer available to new users". So does `gemini-2.5-flash`.
3. The terms did not let an app change Google's search answers or mix other content into them. So they could not be a tool's result that another model words.
4. **What works:** Google News' feed and Wikipedia's API answer from the Mac without a key, in under a second. Given 20 headlines and a Hinglish question about the repo rate, Helium answered correctly in Hinglish and named the publishers.
5. Helium is slow: 32 seconds for one word and 83 for that answer.

## Not found

- The current terms page, and the free daily limit of each model on this key.
- How far Google allows its News feed to be read by a program. It is asked only when a question needs it.

## Decision

ADR-270: our own `web` tool, which any model may call.
