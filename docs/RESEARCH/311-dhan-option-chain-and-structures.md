# 311 — Dhan's option chain, and trading structures through it

**Question.** What does Dhan give for a live option chain, how are several legs sent, margined, charged and settled, and how do good platforms show it?

Dhan's own documentation site returned only its first page to our reader. Its content was read from copies on GitHub and from Dhan's Python package. Everything marked "to check" is asked for by `make dhan-options-check`.

## Sources (all read 2026-12-25)

| Source | What it says |
|---|---|
| https://github.com/dhan-oss/dhanhq-skills (Dhan's own: option chain, orders) | `POST /v2/optionchain` with `UnderlyingScrip`, `UnderlyingSeg`, `Expiry`: last price, open interest, volume, implied volatility, Greeks, best bid and offer for each strike. One question every 3 seconds. Order states, and `/orders/slicing` for large ones. |
| https://github.com/Kalaiviswa/dhan-api-v2-docs (a copy of the v2 documents) | Margin for several legs: `POST /v2/margincalculator/multi`. Feed: 5 connections, 5,000 instruments each, 100 in a message. Free balance is spelled `availabelBalance`. |
| https://pypi.org/project/dhanhq/ 2.3.0 | Sends the margin list as `scripList` and `includeOrder`; the documents also write `scripts` and `includeOrders`. To check. |
| https://madefortrade.in threads 61689, 95521, 97007 | Orders by API need a fixed address registered at Dhan since 1 April 2026. Market orders by API become limits since 21 March 2026. |
| NSE circulars FAOP77189 (from 2 November 2026) and FAOP77683 (from 1 December 2026) | Largest order: NIFTY 1,800, BANKNIFTY 600, FINNIFTY 1,200, MIDCPNIFTY 2,800, NIFTYNXT50 600. Dhan's instrument list carries the figure as one more than the largest allowed size in whole lots. |
| https://dhan.co/pricing | ₹20 an order; ₹20 for an option that ends in the money. |
| https://onetradejournal.com/brokers/stt-hike-2026-impact | Securities tax on options from 1 April 2026: 0.15% on sale and on exercise. Already in `costs/schedule.py`. |
| https://tradesmartonline.in/blog/nse-trading-hours-change-7-december-2026/ | From 7 December 2026 options trade to 3:45 PM, and index options on their expiry day to 3:30 PM. Settlement uses the average of 3:00 to 3:30 PM. |
| https://dhan.freshdesk.com article 82000879978 | Share options end in delivery. No new ones on expiry day, and the full value is needed before 10 AM that day. |
| https://blog.sensibull.com (payoff table) | Payoff drawn for expiry and for a chosen day, with most profit, most loss, break-evens and chance of profit beside it. |

## Findings

- One chain question every 3 seconds is too slow alone. The feed carries prices in between; open interest and volatility wait for the next chain.
- There is no order for a whole structure. Every platform sends the legs one by one.
- 10 orders a second, 250 a minute, 1,000 an hour and 7,000 a day. A four-leg structure is far inside this.
- Good platforms put a price press, the legs and the payoff on one screen. Ours does too.

## Read from the real account, 2026-12-26, 12:30 AM IST (no order sent)

- Margin for several legs works with `scripList` and `includeOrders`, and answers `totalMargin`, not `total_margin` as the documents say. On made-up prices, one lot of four NIFTY legs 100 points wide on each side needs ₹77,992; its two sold legs alone need ₹286,428. So Dhan does count protection across legs.
- `/fundlimit` has `availabelBalance`, as expected.
- `/optionchain`, `/optionchain/expirylist` and `/marketfeed/ltp` all answered 502 for that minute. The chain is still unread.
- `/ip/getIP` answered 200 with "Something went wrong", so whether an address is registered is unknown.

## Decision

ADR-282. Volatility and Greeks are worked out here from the middle of bid and offer, not taken from Dhan, so the chain and the payoff agree with each other.

**Confidence.** High on hours, taxes and largest orders. Medium on field names, until the check has run against the real account.

## Not found

- Whether a margin answer counts legs already sent in the same second.
- How Dhan shows an option after it is settled: gone from the positions, or listed with zero. The book treats both the same.
