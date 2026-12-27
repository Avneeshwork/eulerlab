# 317 — Claude model prices and quality scores

**Date:** 2026-12-27 · **Confidence:** high for prices, medium for scores.

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Anthropic pricing page | https://www.anthropic.com/pricing | 2026-12-27 | Primary |
| Artificial Analysis Claude leaderboard | https://artificialanalysis.ai/leaderboards/models | 2026-12-27 | Secondary |

Both pages were fetched 2026-12-27 (earlier session, before context compaction).

## Findings

**Prices per million tokens (input / output):**
- Haiku 5.5: $0.10 / $0.50 (prompts over 100K tokens: $0.50 / $2.50)
- Sonnet 5.5 and 5.6: $2 / $10
- Opus 5.5 and 5.6: $4 / $20
- Fable 5.2: $8 / $40

**Artificial Analysis v5.1/5.1.1 scores (higher = better):**
- Opus 5.6: 65
- Sonnet 5.6: 59
- Haiku 5.5: 34

Sonnet 5.6 and 5.5 are the same price. Claude Max includes $100 and Ultra $200 of API credit a month (expires each cycle); Pro has none. Bought credit lasts a year.

## Decision

One tough agent request ≈ 10K in + 15K out ≈ Rs 15 on Sonnet. 50 a month ≈ Rs 750, fitting inside the Rs 800 non-Haiku share of the Rs 1,000 budget.

Sonnet 5.6 replaces 5.5 in `config/llm.yaml` (same price, higher score). Haiku 5.5 stays (no 5.6 yet, and its price is 20× lower).

## Not found

- Sonnet 5.6 knowledge cutoff date (not published; not added to `config/model_cutoffs.yaml`).
- Claude Fable 5.2 on Artificial Analysis (listed at $8/$40 but no quality score found).
