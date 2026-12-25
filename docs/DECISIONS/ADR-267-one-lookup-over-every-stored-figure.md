# ADR-267: one lookup over every stored figure

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** the operator, after "best annual return" was fixed by adding that ranking: "but just doing this i am leave edge case". Right. Each fix taught the agents one more question. "Which strategy did best in 2024", "do two strategies move together" and "how much have my books paid in costs" were each a new gap, though every figure was on a page. A desk had no lookups at all, only its own records.
- **Options:** (a) more question patterns; (b) more narrow tools; (c) one tool that takes a SQL SELECT over the stored figures.
- **Choice:** (c). `assistant/figures.py` offers 16 tables: strategies, their months and their falling-market figures, books, their days, holdings and orders, indices by day and month, stocks, the Ideas lists, FII and DII flows, the economy, datasets, the agents and holidays. The panel and every desk use it. It replaces nine narrow tools in the panel's requests, which keeps them inside Groq's 8,000 tokens a minute.
- **Why:** the question decides the query, so nobody has to plan for it. The database adds, averages and ranks; the model only words the result. The tables come from the same functions the pages use.
- **It cannot change anything.** Each question gets copies in a new in-memory database, SQLite's authorizer refuses all but reading, and a query stops after five seconds. No backtest is run and no trial is counted.
- **Cost if wrong:** a model can write a query that runs and answers a slightly different question. So names are matched with spelling forgiven, missing values sort last, an empty result lists what the column really holds, and `make ask-eval` scores the answers against reference queries.

**A ready-made answer must understand every word (changes ADR-260).** On 55 questions nobody planned for, eight were caught by an answer written in code that was about something else: "which strategy made the most in 2024" got the best of all years. `everyday.direct` now answers only when it knows every word of the question; one unknown word sends it to the model. With no model it says it cannot answer now, and gives nothing else.

**One definition of a falling market.** The `falling_market` table reads the figures research 300 stores (`make falling-market`), with its rules for who is ranked, so a query and the Library give one answer.

**What the first 24 questions on the operator's Mac found** (gpt-oss-20b, 25 December: 14 right). Three right answers were thrown away by the number check: it took the 50 in "Nifty 50" and the 23 in "23 March 2020" for made-up figures, and "lost 4,289" for one, because -4,288.68 was held. It now reads index names, held dates, and a loss said beside a word for a loss. An average over no rows came back as one empty row, which looked like an answer; it now says what the column holds. A count was over two strategies with like names. Two wrong answers had passed: the scorer now checks signs, and whole lists where a list was asked for.

**The second round** (six questions: four right, both earlier misses among them). Both new misses took the wrong one of several like names, although a note said there were several. So code now settles a name: the closest, and of those the one named just so. Only when several are equally close does the result list them. The monthly tables also carry the year, because SQLite's own date function finds none in 2024-03. The flows columns are named for buying, because a net purchase was read as a sale, and a strategy that does not beat the luck bar may not be called reliable.

**Your questions to a desk use your share of the day.** 30 of each model's 100 free requests are kept for the operator (ADR-250), but a question typed to a desk was counted as the agent's, and refused after 70. It now counts as yours.

**Why a found figure was "not held".** A question's last request carries the lookups' results as plain text, and it left out what each one had asked. The model read "r, 56.26", could not tell what it was, and said it was not held. Each result now comes with its lookup. This is every agent's last request, not only the panel's.

**What the model is sent (changes ADR-245).** A desk's chat now carries lookups, and its results go to the same approved, zero-retention hosts as the panel's. Gemini is not one of them: it reads published papers only.
