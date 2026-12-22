# ADR-234 — Test the operator's gold rule as written, on data its backtest never saw

**Context.** The operator sent a gold opening-range and fair-value-gap rule with a five-year backtest of +7.6% and asked to use it. Its settings were chosen on those same years.
**Options.** (a) Paper trade it at once; (b) rebuild it unchanged and judge it on the eight months after its backtest, then repeat its own window; (c) retune it.
**Choice.** (b): `strategies/studies/gold_orb_gap.py`, card H-0390, Delta's gold costs. It reuses `judge`, `account` and the loaders of `low_fee_scalps.py`; `judge` takes the t it needs, 2.0 here because one card ran alone. No gate entry, no ledger trial, as in ADR-231.
**Why.** New data is the only fair test of settings that were already fitted, and repeating the old window shows the rebuild is right.
**Cost if wrong.** Research 241: it fails, so nothing is at stake. The unseen window holds only 47 trades, so a small real edge could have been missed.
