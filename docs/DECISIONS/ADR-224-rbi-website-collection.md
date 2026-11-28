# ADR-224 — Collect RBI's weekly statistics and policy decisions from rbi.org.in, despite its disclaimer

**Context.** RBI's website disclaimer prohibits caching its content (research 199). Its press releases hold what no open source has: weekly forex reserves, fortnightly bank credit, deposits and M3 as first printed (the Weekly Statistical Supplement extract), every policy repo decision, and today's policy rates. MoSPI's copies of RBI tables are monthly and about 17 months behind.
**Options.** (1) Open sources only; (2) collect from rbi.org.in, accepting the risk; both.
**Choice.** Both. Operator, 2026-11-28: "1 and 2nd both we need data anyhow". `ingest/rbi.py`: month listings by the page's own form, each WSS extract and MPC resolution once, the home page once a day; one request every 3 s; pages land in `landing/rbi/` and are never committed to the repo (tests use hand-written copies of the layout).
**Why.** The weekly first prints are the only point-in-time source for reserves, credit and money, and the operator accepted the same kind of risk for NSE (ADR-006).
**Cost if wrong.** RBI could block the Mac's address or object; the landed pages would then be the only copy, and the source would need replacing with DBIE (whose disclaimer allows reproduction with the source named) or MoSPI's lagging tables.
