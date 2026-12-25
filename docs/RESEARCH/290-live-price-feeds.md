# 290 — How do Angel One, Delta Exchange and Dhan send live prices?

**Date:** 2026-12-24 · **Confidence:** high for Delta (read off its live socket) and for the Angel and Dhan byte layouts (their own packages); medium for limits and delay; Angel and Dhan sockets have **not** been run from here

## Question

What does a live chart need from each venue: address, login, message format, limits, cost, and how complete the prices are?

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Angel One's Python package, `smartapi-python` 1.5.5 | https://pypi.org/project/smartapi-python/ | 2026-12-24 | broker's code, read |
| Dhan's Python package, `dhanhq` 2.3.0 | https://pypi.org/project/dhanhq/ | 2026-12-24 | broker's code, read |
| Dhan's public instrument list | https://images.dhan.co/api-data/api-scrip-master-detailed.csv | 2026-12-24 | broker's data, parsed whole |
| Dhan live feed documentation | https://dhanhq.co/docs/v2/live-market-feed/ | 2026-12-24 (search result; the page came back cut) | broker's docs |
| Dhan Data API plans and the end of the free-with-trades offer | https://dhan.co/support/platforms/dhanhq-api/what-are-the-available-api-subscription-plans-and-how-can-i-subscribe-to-them/ and https://dhan.co/support/platforms/dhanhq-api/is-the-dhanhq-data-api-subscription-free-if-i-execute-a-minimum-number-of-trades-every-month/ | 2026-12-24 (through a summarising reader) | broker's help |
| Delta Exchange India live socket | wss://public-socket.india.delta.exchange | 2026-12-24 | messages recorded |
| Delta Exchange API documentation | https://docs.delta.exchange/ | 2026-12-24 (cut short by the reader) | exchange's docs |
| F&O trading extended to 15:45 for most contracts | https://freepressjournal.in/business/nse-extends-fo-trading-till-345-pm-for-most-contracts-new-settlement-rules-take-effect | 2026-12-24 (search result, not opened) | news |
| TradingView's libraries and who may use them | https://www.tradingview.com/free-charting-libraries/ | 2026-12-24 | vendor |

## Findings

**Angel One.** Binary packets, prices in whole paise, time in milliseconds. The SnapQuote mode carries the last trade, day figures, open interest and five levels each side. Free with the account. The package's socket sets `ssl.CERT_NONE`: it does not check who it is talking to, on a connection that carries the login. We use our own.

**Dhan.** Binary packets, prices as 32-bit floats. The Full packet (code 8, 162 bytes) has the same content. Live prices need the Data API, Rs 499 a month plus tax. Five connections an account, 5,000 instruments each, 100 a message. The instrument list held 135,000 options that day. One access token is live at a time.

**Delta Exchange India.** Public, no login. The older channel name `all_trades` is refused ("subscription forbidden on this invalid channel"); the working names are `trades`, `ob_l1` (best bid and ask, about ten a second) and `ob_l2` (fifteen levels a side, about two a second; read 2026-12-25). Messages use short names: `p` price, `s` size in contracts, `sy` symbol, `t` trade time in microseconds. An unknown symbol is accepted in silence, so we ask REST first. A quiet coin (BNB) can go 20 seconds without a trade, so the book is what shows the line is alive.

**Delay, Delta, measured 2026-12-24 on 153 BTC trades from a cloud machine:** from our server to the page, median 8 ms, 95th percentile 16 ms (it was 37 and 42 ms with 40 ms batching). From the trade itself to the page, median 0.36 s, 95th percentile 0.58 s. A Mac in India may differ.

**Drawing, made-up prices, 190 a second, 7,200 candles, all eight indicators, a browser without a graphics card:** 31 frames a second at first, with the processor full. The library redoes every point of a line when its last one moves. With the candles moving on every frame and the other lines taking turns: 60 frames a second, no pause over 50 ms. With the processor slowed four times the same load still gives only about 15.

**TradingView.** Advanced Charts and Trading Platform are licensed to companies for public sites. The open `lightweight-charts` library, already used here, is what is left.

## Decision

ADR-241.

## Not found

- How often Angel One and Dhan send a price. Measure on the Mac in market hours (T-4862).
- What clock Dhan's trade time uses (A-222).
- Whether a second Angel One login ends the first (A-221).
