# ADR-282 — A live option chain, and structures traded from it

**Context.** The operator, 2026-12-25: "dhan for options also and check how will you integrate live option chain on option to trade and build live structures, research and implement". The Options page showed end-of-day files only, and the Trade page sends one option at a time. Dhan has no order for several legs at once.

**Options.** (a) Send the legs as separate orders from the Trade page. (b) Dhan's basket or a third party's. (c) Our own book whose unit is the whole structure.

**Choice.** (c), one class for paper and real (`structures/book.py`). Legs go as limit orders, what is bought first. Nothing is sent until every leg has a bid and an offer, and no leg goes past the worst price shown at the review. If the rest does not fill in time, the filled legs are closed again, or kept if the operator said so. Profit, stop, target and close belong to the whole. Real money is off until `make dhan-options-check` has passed and REAL MONEY is typed, lasts until midnight, and needs a second press for each structure. No limit is set until the operator sets one (ADR-262).

**Why.** Buying first means protection is there before the option it protects, and Dhan's margin for the pair is lower. Limit orders only, because Dhan turns market orders into limits anyway (research 311). A limit on the whole is what the operator thinks in; per-leg stops can leave one side open.

**Cost if wrong.** Between two legs the market can move: opened again and closed, a structure costs the gap and charges on the legs that filled. Stops and targets work only while the workbench runs, because Dhan cannot hold one for several legs.

**Changed 2026-12-26.** Twelve ready-made structures stood above the legs. The operator asked for them to go ("remove these suggestions"), so structures are built from the chain only.
