# ADR-269: Gemini for everything but accounts

**Date:** 2026-12-25 · **Status:** accepted · changes ADR-264, which let Gemini read published papers only

- **Context:** Operator, 2026-12-25: "AI model is not understanding hindi, hinglish", then "use gemini with controlled data loss to gemini" and "other than accounts keep no restrictions let's work first". There is no Claude credit, and Groq's free models are weak in Hindi (research 302) and refuse long requests. Google may keep, read and train on what its free tier is sent.
- **Options:** papers only, as before; Gemini after Groq; Gemini first for your questions.
- **Choice:** the last, with accounts kept back in code (`assistant/private.py`). "Accounts" is read as broker and trading accounts (balances, margin, holdings, positions, orders, profit), live books, logins and keys. Strategies, research, paper books and agents' work may go. Agents keep Groq first and reach Gemini behind it, so the few Gemini requests a day are yours.
- **Added the same day** ("ensure no sensitive data gets leaked"): a question naming a broker or your own money, shares or login is kept back too, as are emails, phone, PAN, Aadhaar and card numbers, keys, and an account figure in a document. A broker PIN is removed whatever its length.
- **Tried on the Mac, 2026-12-25:** 32 ways of asking about one's own money were written by hand; 15 got past the first list of words and were added, with a test for each. A PIN straight after a line break was not removed and now is. 3.8 Flash and Helium answered HTTP 503 every time, so 3.5 Flash-Lite did the work, and it answered most Hindi questions in English.
- **Why:** free, and the operator accepted the terms. An account question goes to Groq, which keeps nothing.
- **Cost if wrong:** what was sent cannot be taken back. The words that mark an account are a list, so an unusual way of naming one could pass if you type the figures yourself. Remove `chat_first` from `config/llm.yaml` to keep your questions from Google.
