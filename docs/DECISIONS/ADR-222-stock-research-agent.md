# ADR-222: a stock research agent that ranks stocks from every signal family

**Context.** The operator asked for an Indian equity research agent that finds good stocks from fundamentals, macro, technical, news and other data, inside the agent network and testable by backtest (2026-11-28). The screener (ADR-136) shows what single models hold; nothing combined the families into one forecast with its evidence.

**Options.** (a) An LLM that reads data and picks stocks. (b) A new screener model per family. (c) One walk-forward forecast over all families (`research/combine.py`, ADR-192), ranked in code, with a model writing grounded notes only.

**Choice.** (c). Fundamentals (from the annual statements, A-107) and futures open interest become point-in-time language fields (`research/pit_fields.py`, min lag 1). Fourteen signal cores in `config/stock_research.yaml`. Two books: swing (5 sessions, long only) and intraday (long and short, cash, 1x). Weights are fitted on 2005-2023 only; each book's screen is recorded once per fingerprint. Tonight's ranking applies the last month's weights to the live data. Every night's list is logged and scored forward. Groq writes two-sentence notes; `grounding.check` drops any with an unsupported number. Macro and news are evidence beside an idea, not ranking inputs: macro history here starts in 2026 and stock news tone is model-judged and recent, so neither has a backtest yet.

**Why.** Code ranks reproducibly, and its backtest is the engine's own numbers. An LLM's picks could not be backtested or kept free of look-ahead. The forward log is the one test that cannot be fitted.

**Cost if wrong.** The combined screen raises the firewall bar by one row per book. If the families add no edge, the forward record shows it within weeks and the lists cost nothing else. Nothing trades on them.
