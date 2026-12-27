# ADR-289 — Articles that answer your request, with real sources

**Context.** Operator, 2026-12-27: the article was "very bad", it was on another subject than the one typed, and no video type was offered. The request was used only to search our notes and never reached the model. The article was one request, from one 150-word note. The film styles showed only after a script had been written and its shots planned. The operator then asked for an article "which can be published publically", dated, "in human written way not like a bot".
**Options.** (a) A longer prompt; (b) several requests, from more notes and published papers, with code measuring the result; (c) a paid writer model.
**Choice.** (b), in `agents/content_article.py`: read the request, find sources, plan, write in two parts, edit once or twice. The request goes to the model word for word at every step. Papers come from our library and the public searches; code writes the reference list, so a source cannot be invented. A sentence that breaks a rule is removed, and under 800 words there is no article. There is no template for an article. The page shows it as a reader sees it, and Copy keeps headings, tables and links. A video's length and style are chosen before its script is written, and any draft can become a script.
**Why.** Research 316. The old article failed on material and on listening, which a longer prompt does not fix.
**Cost if wrong.** Up to 6 free requests an article, so the agent's limit is 24 a day, and Gemini Helium is asked first for it. If articles crowd out the other desks, take `content` out of `hard_agents` in `config/llm.yaml`.

**What changed in the rules.** The two models on the Ideas page may be told in public when the operator names the topic: how each picks stocks, how it was tested and where it is weak. Never its results or its verdict (research 292). Unasked, a strategy that passed is still never told, as in ADR-248. "Lost half its value" now counts as a performance figure.

**Addendum, 2026-12-27: the privacy lock.** The second real run failed. One of our metric notes
says "live book", so the lock refused the whole request to the strong models. The lock is
unchanged. The writer now leaves out any note, paper or sentence that the lock's own check
(`private.about`) reads as being about an account. Cost if wrong: an article misses a harmless note.

**Addendum, 2026-12-27: after the third run.** It credited a 1996 paper with results for 2002 to
2017, because our library's summary mixed in newer studies. The summary is corrected, and a sentence
on years after a paper's own is no longer shown to the writer. An example that loses a line to a rule
now goes whole. Invented memories ("I have been wrong before") and talk of our screens are faults.
The strategy's facts now say that the test trades at the next close and counts no slippage.
