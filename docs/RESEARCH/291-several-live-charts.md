# 291 — How should several live charts share one screen without slowing down?

**Date:** 2026-12-24 · **Confidence:** high for the libraries (their code was read and run) and for the before and after timings; low for the exact frame rate on the operator's Mac, which was not measured

## Question

Which free parts give resizable, floating and separate-window charts and TradingView-like drawing tools, and what does it take to keep several live at once?

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Dockview for React, 8.11.1, MIT | https://www.npmjs.com/package/dockview-react | 2026-12-24 | package, read and run |
| `lightweight-charts-drawing` 0.12.2, MIT | https://www.npmjs.com/package/lightweight-charts-drawing | 2026-12-24 | package, read and run |
| `lightweight-charts` 5, Apache 2.0 | https://www.npmjs.com/package/lightweight-charts | 2026-12-24 | package, read and run |

## Findings

**Frame rate.** Made-up prices, about 200 a second for each symbol, one-minute charts with 7,200 candles, twelve symbols in the watchlist, a browser without a graphics card:

| Screen | Every chart draws every frame | Two charts a frame |
|---|---|---|
| 4 charts, volume and one average | 38 frames a second | 59 |
| 4 charts, eight indicators each | 30 | 54 |
| 8 charts, volume and one average | 35 | 60 |
| 4 charts, processor slowed four times | 10 | 14 |

More than half of the time was the browser painting without a graphics card. A real screen should do better; that is not measured.

**Real Delta feed.** Four coins on four charts, all live; the newest price took 9 ms from our server to the page.

**Drawings before the loaded candles.** The drawing library places such a point by counting back at the last candles' spacing, which ignores nights and weekends. We leave those drawings off the chart.

**Not found.** No sign of how many people use the drawing library in production.

## Decision

ADR-242.
