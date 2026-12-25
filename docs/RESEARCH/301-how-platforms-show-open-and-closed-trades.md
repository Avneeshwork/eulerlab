# 301 — How trading platforms show open trades, closing and history

**Question.** The operator, 2026-12-25: "think proper about how to show live trade where to keep history and order closing and other feature take reference and do". What do platforms he may know do?

## Sources (all read 2026-12-25)

| Source | What it says |
|---|---|
| Delta Exchange India help, https://deltaexchangeindia.freshdesk.com/support/solutions/articles/80001132531-how-to-close-an-open-position-on-delta-exchange | Close from the Positions table, at the market or at a limit, for 25, 50, 75 or 100% of the position. Its limit close fills what it can at once and cancels the rest. |
| TradingView help, https://www.tradingview.com/support/solutions/43000786138-what-is-the-account-manager/ | A panel under the chart: Positions, Orders, History (filled, rejected and cancelled orders), and Account history (closed positions with entry, exit and result). |
| Bybit help, https://www.bybit.com/en/help-center/article/How-to-navigate-Bybit-perpetual-futures-contract-trading-page | Positions, P&L (closed, after fees), Open Orders, Order History, Trade History. |
| Bybit help, https://www.bybit.com/en/help-center/article/FAQ-PL-Calculation | A closed result includes the opening fee, the closing fee and funding. |

## Findings

- All keep it in a panel under the chart, and all keep closed trades apart from the list of orders.
- A closed result is shown after the fees of both ends, so it can be a loss when the price moved the right way.
- On Delta's demo account, a finished order that closed something carries entry, exit, margin and result in `meta_data` (research 299).

## Decision

ADR-266.

**Confidence.** High on the layout. Medium on `meta_data`: seen on the demo account only, and Delta does not document it.

## Not found

- A Delta page that says how far back its order history goes. We keep reading until it ends, or 2,000 orders.
- Funding by trade at Delta. It is listed by payment only.
