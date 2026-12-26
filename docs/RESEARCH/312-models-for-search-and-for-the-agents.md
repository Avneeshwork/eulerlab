# 312 — Models for search, and a stronger free model for the agents

**Question.** Which model should search our records, and which model on NVIDIA's free service is best for the agents?

## Sources (all read 2026-12-26)

| Source | What it says |
|---|---|
| https://artificialanalysis.ai/models/kimi-k3-1-pro (and the pages for each model below) | Intelligence Index v5.1.1: Kimi K3.1 Pro 43, Inkling 2 Small 28, GLM-5.3 Flash 26, Qwen4 35B 24, Nemotron 3.5 Super 13, gpt-oss-120b 4. Avoids made-up answers: Nemotron 3.5 Super 69.5%, Gemini 3.8 Flash 44.9%, gpt-oss-120b 13.1%, MiniMax M3.1 Flash 6.3% |
| https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf (version of 19 September 2025) | For testing, not production (1.2, 1.4). No confidential or personal data (2.6, 4.3). Content stored 30 days for some services (2.4). Used to improve NVIDIA's products, AI models included (3.3) |
| https://arxiv.org/abs/2612.02850 (NVIDIA's own paper) | Retrieval score: Nemotron 3.5 Embed 8B 75.45, its 1B 71.04, Qwen3 Embedding 8B 70.88, EmbeddingGemma 300M 62.49. No Hindi score is given |
| https://huggingface.co/intfloat/multilingual-e5-small | MIT licence, 384 numbers a passage, 512 tokens read, about 100 languages, "query:" and "passage:" in front of each text |
| https://artificialanalysis.ai/articles/gemini-helium | Gemini Helium: 55 at its deepest thinking, 50 at its default. Made-up answers 18% at the deepest |
| https://felloai.com/gemini-helium/ (secondary) | Free tier exists, no limit given. By thinking level: 55, 50, 40, 25, 21 |
| https://dev.to/gde/gemini-4-helium-against-neon-hydrogen-carbon-argon-flash-and-gemma-same-scores-smallest-bill-2o8l | `gemini-4-helium` and `gemini-helium` are both listed; treated as one model |
| https://huggingface.co/moonshotai/Kimi-K3.1-Pro | 1,561 GB, so it cannot run on this Mac |

## What was tried on the operator's key (made-up prompts, 2026-12-26)

| Model | Result |
|---|---|
| Nemotron 3.5 Super (`nvidia/nemotron-3.5-super-vl-120b-a12b`) | Answered all six, five right: tool call, Hindi, Hinglish, code, look-ahead. First word in under 0.5 s |
| Nemotron 3.5 Lightning 30B | Answered; four of six right |
| Inkling 2 Mini | Three of six failed with error 503 |
| Kimi K3.1 Pro, MiniMax M3.1 Flash, GLM-5.3 Flash, Step 5 Preview, Inkling 2 Small, Qwen4 35B | Timed out every time, Kimi on 4 tries up to 3 minutes |
| Nemotron 3 Ultra | Error 404, not open to this account |
| NVIDIA's hosted search models (4 tried) | All failed |

The one Nemotron got wrong: it worked a figure out where it should have said the notes do not hold it. `grounding.check` catches such figures here.

## Search, on our own records

`make find-eval`, 45 questions, part in Hindi and Hinglish. Right record in the first five:

| Search | Shown (30) | Hidden (15) |
|---|---|---|
| Before: first 1,500 characters of each file, words | 19 | 9 |
| Whole files, words | 26 | 12 |
| Words and meaning, question as typed | 26 | 14 |
| Words and meaning, Hindi put into English words only | 30 | 12 |
| Words and meaning, both | **30** | **13** |

The last three were chosen between on the shown questions. The hidden ones were looked at after each, so 13 is slightly flattering.

## Decision

`multilingual-e5-small` on this machine, and Nemotron 3.5 Super first for the research agents. Nemotron 3.5 Embed 1B scores higher in general but needs 3.1 GB of disk; the Mac has under 7 GB free and 8 GB of memory. It was not measured on our records.

**By level of task.** Helium (50) first for the hardest single requests, Nemotron (13) for everyday research work and tool loops, Groq for routine work and anything near an account. Helium is not used for everything because it takes 20 to 80 seconds and is assumed to answer 20 requests a day (A-241).

**Confidence.** High that search is better. Medium that Nemotron helps every agent: `make agent-skills` has not yet been run with a real model.

**Open.** NVIDIA's daily limit is not published. Kimi should be tried again.
