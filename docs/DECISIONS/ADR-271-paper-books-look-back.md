# ADR-271: Paper books look back for signals, never for trades

**Date:** 2026-12-25 · **Status:** accepted · changes ADR-150's data rule for engine cards; closes T-4531 for them

- **Context:** Fourteen paper books ran every day from 17 November to 24 December 2026 and never traded. Eight needed 60 to 250 sessions of prices and were allowed only those after the holdout end (17 October 2026), 47 by then. One ranks over 504 sessions and was loaded with 400. Four (one of them also in the first group) use promoter or bulk-deal disclosures, which the reader stopped serving at the research window's end. Only two simply had no signal.
- **Options:** leave the books idle until enough sessions pass (October 2027 for a 250-session rule); read older daily prices to work out signals; read everything, events too.
- **Choice:** the second (operator, 2026-12-25: "Fix all, allow older daily prices"). `engine_book` reads daily bars and delivery from 450 days before its start. Disclosures still come only from after the holdout end, no entry before the start is made or counted, and minute data keeps its rule (`mandate.yaml`, unchanged). A ranking book loads its rule's own lookback when that is over 400 sessions.
- **Also:** the ladder no longer promotes, or fails, a book with no trade. The page says "Checked through" and "No trades booked yet", and shows no yearly return beside a Sharpe at realistic fills, because the two come from different tests.
- **Why:** ranking books already read older daily prices this way (ADR-060), and a price used only to work out an average gives no result away.
- **Cost if wrong:** older daily prices overlap the holdout (from 1 December 2024). They are never scored, but a book's first signals now depend on them. A running book may find it would have traded on a past day: that trade is listed as "not sent", as for any revised data.
