# 209 — The stock research agent: does one forecast over every signal family survive costs? (2026-11-28)

**Question.** Fourteen signals in four families (technical, flow, fundamental,
derivatives; `config/stock_research.yaml`), combined walk-forward by rank IC
(ADR-192), traded only where the forecast beats the round trip. Do the swing
(5 sessions, long only) and intraday (open to close, long and short) books
earn their costs on 2005-2023, and which families carry the weight?

**Sources.** No web search: the method is ADR-192's (Grinold and Kahn's
IR ≈ IC × √breadth; Kakushadze, arXiv 1603.05937, cited there) and the
signals are this platform's own fields. Fundamentals: `fundamentals/annual.py`
(A-107, S-077). Futures OI: `data/derived/stock_fo_daily.jsonl` (research 162).

**Findings.** Pending the first fit (`make stock-research-fit`).

**Decision.** Pending.

**Confidence.** Pending.

**Open questions.** Fundamentals rank survivors only (S-077); futures OI
covers 2021-07 to 2024-11 only (S-078); macro and news are not inputs yet.
