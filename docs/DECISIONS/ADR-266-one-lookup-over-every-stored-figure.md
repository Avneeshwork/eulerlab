# ADR-266: one lookup over every stored figure

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** the operator, after "best annual return" was fixed by adding that ranking: "but just doing this i am leave edge case". Right. Each fix taught the agents one more question. "Which strategy did best in 2024", "do two strategies move together" and "how much have my books paid in costs" were each a new gap, though every figure was on a page. A desk had no lookups at all, only its own records.
- **Options:** (a) more question patterns; (b) more narrow tools; (c) one tool that takes a SQL SELECT over the stored figures.
- **Choice:** (c). `assistant/figures.py` offers 16 tables: strategies, their months and their falling-market figures, books, their days, holdings and orders, indices by day and month, stocks, the Ideas lists, FII and DII flows, the economy, datasets, the agents and holidays. The panel and every desk use it. It replaces nine narrow tools in the panel's requests, which keeps them inside Groq's 8,000 tokens a minute.
- **Why:** the question decides the query, so nobody has to plan for it. The database adds, averages and ranks; the model only words the result. The tables come from the same functions the pages use.
- **It cannot change anything.** Each question gets copies in a new in-memory database, SQLite's authorizer refuses all but reading, and a query stops after five seconds. No backtest is run and no trial is counted.
- **Cost if wrong:** a model can write a query that runs and answers a slightly different question. So names are matched with spelling forgiven, missing values sort last, an empty result lists what the column really holds, and `make ask-eval` scores the answers against reference queries.

**A ready-made answer must understand every word (changes ADR-260).** On 55 questions nobody planned for, eight were caught by an answer written in code that was about something else: "which strategy made the most in 2024" got the best of all years. `everyday.direct` now answers only when it knows every word of the question; one unknown word sends it to the model. With no model it is still shown, under "This may not be what you asked for."

**One definition of a falling market.** The `falling_market` table reads the figures research 300 stores (`make falling-market`), with its rules for who is ranked, so a query and the Library give one answer.

**A loss may be said without its minus.** The number check threw away "lost 42.96%" because the figure held was -42.96. It now accepts that beside a word for a loss, and nowhere else.

**What the model is sent (changes ADR-245).** A desk's chat now carries lookups, and its results go to the same approved, zero-retention hosts as the panel's. Gemini is not one of them: it reads published papers only.
