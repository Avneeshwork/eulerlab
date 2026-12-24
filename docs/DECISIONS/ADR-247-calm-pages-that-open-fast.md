# ADR-247 — Calm pages that open fast

**Context.** Operator, 2026-12-24: "revise whole ui to look better and easy to load". Timed on a copy of the real data, a page took seconds to minutes, and no two pages shared a layout: four kinds of tab switch, coloured blobs behind the figures, agent cards that pushed the figures down, whole Python tracebacks on the paper books.
**Options.** (a) A new design system; (b) keep the glass look of ADR-093 and take away what competes with the figures; (c) speed only.
**Choice.** (b). Glass is only for what floats (top bar, dialogs, assistant); cards are plain. One switch, one skeleton while loading, a page's title and its agents on one line. A paper book is one line that opens, with its failure in plain words (`web/lib/plainReason.ts`; the full text is inside). `make workbench` serves built screens, and the server stopped repeating work (`docs/HISTORY.md`, 2026-12-24).
**Why.** The operator asked for glass, so (a) would undo their choice. Blur on every card also cost paint time. Most of the wait was the server, so looks alone would not have made it fast.
**Cost if wrong.** CSS and one component: revert the commit. The built screens need `make workbench-dev` when editing the front end by hand.

Four colours, as before (`web/app/tokens.css`); `--thumb` is the one new token.
