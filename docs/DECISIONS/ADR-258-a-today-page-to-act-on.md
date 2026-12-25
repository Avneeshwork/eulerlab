# ADR-258 — A Today page you can act on, and desks you can talk to

**Context.** Operator, 2026-12-25: nothing on Overview could be acted on, its charts did not move, its news was American, answers sent them to another page, a download could not be stopped, the broker logins looked poor, paper books sat among the data, and the desks could only be typed to.
**Options.** News: (a) the stored Currents tape, mostly US company stories; (b) a paid Indian feed; (c) Google News' India edition, read as it appears. Voice: (a) a hosted speech service: a key, a cost, and the sound leaves; (b) a speech model run here: over 100 MB on a Mac with about 3 GB free; (c) what the browser already has.
**Choice.** (c) for both. Overview has things to decide, stuck paper books and stock ideas with their buttons, then a chart that opens on today's session. An answer opens in full where it was asked. A download stops at the next safe point and keeps what landed. Paper books left the Data page: they follow the data by themselves, and the Paper trading page shows a button only when they are behind.
**Why.** Free, nothing to install. Google's headlines are for reading only: nothing is stored, so no backtest can use a story without the time it was first seen.
**Cost if wrong.** Google can change or refuse the feed; the page then shows the stored India stories and says so. Speech recognition differs by browser.

**Where a voice goes.** Answers are read only by voices installed on this computer. Speech becomes words on this computer where the browser can do that: Chrome 139 and later, after one download. Where it cannot, as in Safari, the browser may send the sound to its maker. The page says so and waits for a click before it listens (research 296). In the office, spoken words fill the box and wait, because the same words can be a question or an instruction.

**Stopping.** A source stops between two files, never inside one. A step that rewrites a built table finishes first (`daily_feed.REBUILDS`).

**Logos.** The four brokers' marks label their own logins, nothing else. They are the brokers' trademarks.

**2026-12-25, later:** the operator asked for the decision, paper book and stock idea cards at the bottom of the Overview. The market, its news and the pulse now come first.
