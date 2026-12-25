# 295 — Why did Groq stop answering?

**Date:** 2026-12-24 · **Confidence:** high for the limits, medium for how the day is counted.

## Question

The assistant and the agents often said Groq could not answer. The key is good. What changed?

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Groq, Rate limits, free plan table | https://console.groq.com/docs/rate-limits | 2026-12-24 | Primary |
| gpt-oss-20b tokenizer (`tokenizer.json`) | https://huggingface.co/openai/gpt-oss-20b | 2026-12-24 | Primary |
| `x-ratelimit-limit-requests` header on a real reply, operator's Mac | (measured) | 2026-12-24 | Measured |

## Findings

1. **The free allowance is a tenth of what the config said.** `openai/gpt-oss-120b` allows 10 requests a minute and **100 a day** (8,000 tokens a minute, 200,000 a day). Research 123 read 1,000 a day on 2026-10-29. The live header agrees with the new number.
2. **Limits are for the whole organization, not per key.** A second key does not help.
3. **Each model is listed with its own numbers.** `openai/gpt-oss-20b` has another 100 requests and 200,000 tokens.
4. The agents' own daily budgets add up to 337 model requests, so they alone could use up the day three times over.
5. **Most refusals on the operator's Mac were not the daily limit.** 43 were HTTP 413: one request larger than the 8,000 tokens a minute. The size was guessed from characters alone and guessed low on code and figures. Counting letters, digits and other marks apart (0.163, 0.612 and 0.532 tokens each) is within 13% of the real tokenizer on 22 texts of this project's kinds.

6. **The size Groq names in a refusal is not a plain token count.** Twelve refusals of one unchanged request named 11,370 to 12,922 tokens. Eight refused idea-writer requests were named 979 to 2,399 above our estimate. (Operator's Mac, `llm_usage.jsonl`, measured 2026-12-24.)
7. **Our estimate reads high, not low, on requests that were answered:** 1.17 times the real count at the median, 0.97 to 2.0 over 225 requests. So a request aims for 68% of the minute, about 5,400 tokens, which leaves room for the extra in finding 6.

## Not found

- What Groq adds to the size it names.
- When Groq changed it, and whether the day is a calendar day or the last 24 hours. The code counts the last 24 hours, the careful reading.

## Decision

ADR-250. The smaller model stands in when the larger one is used up, agents leave 30 of each 100 for the operator's own questions, and a refusal says which allowance ran out and when it is back.

## Open questions

- Groq's paid Developer plan lifts the limits. Not needed until the two free models together run out on a normal day; `data/derived/llm_usage.jsonl` shows it.
