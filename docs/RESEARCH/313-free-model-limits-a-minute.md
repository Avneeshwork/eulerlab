# 313 — How many requests a minute do the free models take?

**Date:** 2026-12-26 · **Confidence:** medium for Gemini Flash and Flash-Lite, low for Helium and NVIDIA.

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Gemini API rate limits | https://ai.google.dev/gemini-api/docs/rate-limits | 2026-12-26 (copy of 2026-11-02) | Primary |
| Limits by tier, read from refusals and AI Studio | https://www.aifreeapi.com/en/posts/gemini-api-rate-limits-per-tier | 2026-12-26 | Secondary |
| One free project's AI Studio page, 2026-10-21 | https://imisofts.com/blog/gemini-api-free-tier-limits/ | 2026-12-26 (copy of 2026-12-25) | Secondary |
| Users asking NVIDIA to raise 40 a minute | https://forums.developer.nvidia.com/t/request-for-nvidia-nim-api-rate-limit-increase-40-200-rpm/380956 | 2026-12-26, title only | Secondary |

All pages were read through a summariser. Groq's numbers are in research 295.

## Findings

1. Google prints no numbers for the free tier. It says they are per project, not per key, and that the day starts again at midnight Pacific time.
2. Others read, on free projects: 3.8 Flash 5 a minute and 20 a day; 3.5 Flash-Lite 15 a minute and 500 a day.
3. NVIDIA users report 40 a minute, and some report refusals below that.

## Not found

- Helium's limits, from anyone. The true numbers are on the operator's own page, https://aistudio.google.com/rate-limit.
- Whether a request that fails counts. We count it.

## Decision

`requests_per_minute` in `config/llm.yaml`: Groq 10, Flash 5, Helium 5 (assumed), Flash-Lite 15, Nemotron 30. Kept by `llm/limits.py` (ADR-284).
