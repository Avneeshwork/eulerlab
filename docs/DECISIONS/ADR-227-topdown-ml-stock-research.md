# ADR-227: top-down machine learning for the stock research agent, tested before it ranks anything

**Context.** The operator asked for an ML framework with a top-down approach for the Indian stock research agent, built from the data already collected and from published research (2026-12-17). The agent's linear books lose money at realistic fills (research 209).

**Options.** (a) Replace the agent's linear forecast with a model at once. (b) A hard top-down filter: pick a market regime, then the top sectors, then stocks. (c) One booster that reads the market's state, the sector's state and a sector model's forecast beside the stock signals, compared against the linear book and a stock-only booster in three pre-registered screens.

**Choice.** (c), in `research/topdown_ml.py`. Scikit-learn's histogram booster (already a project extra, no new dependency), refitted each January, with fixed settings (A-176). It reuses `combine`'s targets, cost band and screening, which moved into `combine.screen_book` so all three books trade through one path.

**Why.** A hard filter throws away the stock signal whenever the regime label is wrong. Research 182 found a fixed top-5-sector filter lowered every model's return. Trees learn how a signal's weight changes with the market (Gu, Kelly and Xiu 2020; Hanauer and Kalsbach 2023), which is the top-down idea in a form that can be measured. Three screens, all fixed before any run, keep the trial count small.

**Cost if wrong.** Three rows in the experiment store raise the bar for later screens. If the booster adds nothing at realistic fills, the agent keeps its linear books, and the module stays as a research tool.
