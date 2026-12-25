# ADR-264: a strong free model for public papers only, and money kept for the backup

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** the operator asked for AI that does not run out ("credit never goes out") and for a free model near Opus, and added a Gemini key. Google may keep, read and learn from what the free tier is sent (research 298). Paid Claude requests had been refused since 19 November for lack of credit, seen only in run notes. The idea writer on Sonnet could spend most of the Rs 1,000 month, and the backup then stopped too.
- **Options:** Helium as one more fallback for every agent; Helium for public text only; no Helium. For the money: raise the limit; keep a share for the backup.
- **Choice:** Gemini Helium reads each published paper whole and writes notes; Groq drafts the card from them. It is `public_only`: the assistant, every agent and every fallback refuse it, and `research/public_reader.py` takes only a paper, so nothing of ours has a way in. Rs 200 of the month is kept for Haiku. Telegram is told once when credit runs out and once at 80% of the month. Opus, Sonnet and Fable get 240 seconds, not 60.
- **Why:** the strongest free model does the one job that is already public, and reads 60,000 characters of a paper where Groq's minute holds 16,000. The operator's limit does not move.
- **Cost if wrong:** Google learns which public papers we read. If Helium fails, Groq reads the paper as before. If the kept share is too large, Sonnet stops earlier in the month and Groq writes the ideas. Remove `public_reader` or `agent_backup_reserve_inr` from `config/llm.yaml` to undo either.
- **Changed by ADR-269:** Gemini may now be sent anything but accounts and logins.
