# 294 — What must paper orders know about price steps, session times and Delta's rupee rate?

**Date:** 2026-12-24 · **Confidence:** high for price steps and contract terms (read from the lists themselves); medium for session times and the rupee rate (read through a summarising reader)

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Dhan's public instrument list | https://images.dhan.co/api-data/api-scrip-master-detailed.csv | 2026-12-24 | broker's data, parsed whole |
| Delta Exchange India contract terms | https://api.india.delta.exchange/v2/products/BTCUSD | 2026-12-24 | exchange's data |
| Delta Exchange India, USD-INR rate | https://guides.delta.exchange/delta-exchange-india-user-guide/account-setup/usd-inr-rate | 2026-12-24 (summarised) | exchange's help |
| Zerodha, intraday square-off times | https://support.zerodha.com/category/trading-and-markets/trading-faqs/market-sessions/articles/intraday-auto-square-off-timings | 2026-12-24 (summarised) | broker's help |
| Zerodha, closing auction from 7 December 2026 | https://zerodha.com/z-connect/updates/changes-to-closing-auction-session-cas-from-december-7-2026 | 2026-12-24 (summarised) | broker's note |
| Zerodha, stop-limit in place of stop-market | https://support.zerodha.com/category/trading-and-markets/charts-and-orders/order/articles/how-to-use-sl-l-order-like-a-sl-m-order | 2026-12-24 (summarised) | broker's help |

## Findings

- **Price steps.** Dhan lists them in paise: 5.0000 is ₹0.05 for index options. NSE shares are not all 0.05: most listed lines are 0.01, RELIANCE and TCS 0.10, BAJAJ-AUTO 1.00. The list also marks funds (`ETF`), which pay a different tax.
- **Delta.** A BTCUSD contract is 0.001 BTC with a 0.5 step; ETHUSD 0.01 ETH and 0.05. Its taker fee, 0.05%, matches `costs/delta_exchange.py`.
- **Rupees on Delta.** The platform's rate is fixed at 85 to the dollar, for deposits, withdrawals and profit.
- **Times.** Shares trade to 15:30. Options trade to 15:45, except index options on their expiry day, which stop at 15:30. Zerodha closes intraday shares at 15:25 and options at 15:26, and charges ₹50 plus GST for each it has to close.
- **Stops.** NSE stopped stop-market orders on options in September 2021. A stop must carry a limit.

## Decision

ADR-249.

## Not found

- The margin a short option or a crypto position needs. The paper book does not check margin (S-082).
- What share of waiting orders fill when a price only touches them. We count none.
