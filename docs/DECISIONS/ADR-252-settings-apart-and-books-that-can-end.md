# ADR-252: settings in one place, books that can end, charts that open from what is kept

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** the operator asked for a faster Trade page, a way to stop a paper book and get rid of it for good, no tab for data, an Economy page whose charts can be read, and better cards on Performance and Risk.
- **Options:** for data and logins, a tab each, a seventh room, or a drawer at the end of the bar. For ending a book, delete at once, or stop, archive, then delete. For candles, ask the venue on every open, or keep them.
- **Choice:** *Settings* sits at the end of the bar and holds the look, the start page, the model, data, data quality and broker logins. *Stop* ends a book and moves its strategy to the archive; *Delete* is a second, separate step there and takes two presses. One line of each deleted book's result stays in `deleted.jsonl`, and its strategy's trials stay in the ledger. *Candles* are kept on disk per symbol and size, drawn at once, then replaced by the venue's.
- **Why:** you look after data, you do not work in it. A trial counts whether or not its book is kept, so a deletion must not lower the count. Angel One refused one of three charts asked together in 7 of 8 tries, and each open downloaded the same 30 days again.
- **Cost if wrong:** a deleted book's orders and daily values are gone. A chart can show the last candles kept for a second or two before the new ones arrive.
