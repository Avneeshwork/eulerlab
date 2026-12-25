# ADR-250: your questions come before the agents' on Groq

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** Groq's free plan now gives each model 100 requests a day, not 1,000 (research 295). Fifteen agents share it with the assistant, so by the afternoon your own question was often the one refused, and the assistant stopped at the first refusal.
- **Options:** pay for Groq; move the assistant to Claude (paid); use more than one free model and keep a share for you.
- **Choice:** a second free Groq model (`groq-small`, gpt-oss-20b, same key and same data terms) answers when the first cannot; agents stop at 70 of a model's 100 requests; a refusal says which allowance ran out and when it returns. The assistant is also told what is on your screen, so most questions need fewer requests.
- **Why:** free, and no new company sees your data.
- **Cost if wrong:** agents fall back to their fixed rules earlier in the day than they must. A model you pick yourself is never swapped.
