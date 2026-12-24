# ADR-242 — The Trade page: Dockview for the layout, a drawing library for the tools, one stream for every chart

**Context.** Operator, 2026-12-24: several charts on one screen, made small or big, with the tools TradingView has, and no lag. The Charts page showed one chart, with three hand-written line tools and fixed indicators.
**Options.** (a) Write the panels and tools ourselves; (b) `dockview-react` 8.11.1 for panels and `lightweight-charts-drawing` 0.12.2 for tools; (c) TradingView's own platform library.
**Choice.** (b). Both are MIT, free, and pinned to an exact version. (c) is licensed to companies for public sites (research 290).
**Why.** Splitting, floating, tabs, separate windows and saved layouts are Dockview's whole job. The drawing library has 86 tools for the chart library we already use. Our own versions would be weeks of work to do worse.
**Cost if wrong.** The drawing library is young, with one main author. Drawings are saved as plain points and prices, so another library could read them; only `drawings.ts`, `DrawTools.tsx` and `chartEngine.ts` know this one. Layouts live in the browser: clearing its data loses them.

**Rules that follow.**

- **One stream a page.** A browser opens about six connections to a server. A stream per chart would leave a six-chart page unable to load anything, so `lib/liveStream.ts` shares one between every chart and the watchlist. A new symbol opens a second stream; the first closes only once that is up. The stream takes 50 symbols, so the watchlist stops at 35.
- **Two charts draw a frame.** The rest wait their turn (`lib/turns.ts`), so dragging stays smooth however many are open.
- **1,500 candles on the chart**, more as you scroll back. Indicators are worked out from all of them, so a line does not change as you scroll.
- **A drawing from before the first candle is kept but not shown.** The library would guess where it starts, and a guessed trend line is a wrong one.

**Known limit.** A chart in its own window is still run by the main one. Close the main page and it closes too; if the main window is minimised, the browser may slow it.
