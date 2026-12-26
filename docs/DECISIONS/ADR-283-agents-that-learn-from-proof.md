# ADR-283 — Search by meaning, corrections, skill tests, and NVIDIA for research

**Context.** The operator, 2026-12-26: "I want RAG based model which keep improving itself but foundational AI model itself seem weak" and "agents should be strong in their task too". The index held the first 1,500 characters of each file, 46% of all text. Nothing marked wrong was remembered. Ten of the agents that ask a model had no test of their own job.

**Options.** (a) Train or fine-tune a model. (b) A hosted vector database and embeddings. (c) Whole files searched by words and by a small local model, corrections, scored skills, and a stronger free model where the operator allows it.

**Choice.** (c). Search joins words and `multilingual-e5-small`, which runs on this machine (`agents/meaning.py`). "Wrong?" under an answer saves what was right (`assistant/corrections.py`). `make agent-skills` scores each agent on made-up cases, half hidden (`agents/skills.py`). Once a week one piece of guidance per agent may be tried, and is used only if it wins on the hidden cases twice, a week apart. Nemotron 3.5 Super at NVIDIA is asked first by the research agents only (`chat.may_ask`); accounts, logins and keys stay blocked in code, as for Google. The operator chose this knowing that NVIDIA keeps what it is sent and may train on it.

**Added the same day.** The operator: "models optimized for level of task". Three levels: the hardest single requests (new rules and signals, attacks on results, code fixes) go to Gemini Helium first; other research, strategy and coding work and all tool loops to Nemotron; everything that sees accounts, and routine checks, stays on Groq. Each falls to the next when it does not answer.

**Old models removed the same day** ("remove old bad models"): Qwen 2.5 Coder 7B, which was the translator's default but was not installed, and Apodex mini. Groq's gpt-oss-20b is refused to the research agents and kept only as the second free model for questions about accounts. The research agents ask Gemini 3.5 Flash-Lite after Nemotron, before Groq: on one made-up look-ahead question Groq's 120b said yes to a rule that uses a price before it is known, and Flash-Lite and Nemotron did not.

**Helium's backup, the same day.** The operator: "keep nemotron as backup for gemini helium as it is fully used". The hard requests already fell to Nemotron. Reading published papers did not: it fell straight to the drafting model. Now `public_reader_backup` reads the paper first. Questions typed in the app still never go to NVIDIA.

**Why.** Training needs data and a GPU we do not have. The local model costs nothing, sends nothing, and uses PyTorch that the news tone already installs. Measured: 43 of 45 questions find their record, against 28 before and 38 by words alone.

**Cost if wrong.** Strategies sent to NVIDIA cannot be taken back. Its trial terms are for testing, so access may end; the agents then use Groq as before. The hidden cases are few (1 to 5 an agent), so a win can be luck, which is why it must win twice.
