# 297 — What does Delta Exchange India allow, charge and require for leveraged crypto?

**Date:** 2026-12-25 · **Confidence:** high for contract terms, mark price and funding (read from the exchange's own data); medium for rules read through a summarising reader; low for tax

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Product list, tickers, funding and mark candles | https://api.india.delta.exchange/v2/products (and `/v2/tickers`, `/v2/history/candles`) | 2026-12-25 | exchange's data |
| Live socket, `mark_price` channel | wss://public-socket.india.delta.exchange | 2026-12-25 | messages read |
| API documentation | https://docs.delta.exchange/ and https://docs.delta.exchange/api/swagger_v2.json | 2026-12-25 (summarised, end cut off) | exchange's docs |
| Its own Python client, 1.0.14 | https://pypi.org/project/delta-rest-client/ | 2026-12-25 | source read whole |
| Isolated margin and liquidation fees | https://www.delta.exchange/support/solutions?categoryId=undefined&folderId=undefined&articleId=80001199736 | 2026-12-25 (summarised) | exchange's help |
| Liquidation | https://guides.delta.exchange/delta-exchange-india-user-guide/trading-guide/margin-explainer/margin-explainer/liquidation-of-isolated-margin-positions | 2026-12-25 (summarised) | exchange's help |
| Funding | https://guides.delta.exchange/delta-exchange-india-user-guide/derivatives-guide/docs | 2026-12-25 (summarised) | exchange's help |
| Order types | https://guides.delta.exchange/delta-exchange-india-user-guide/trading-guide/order-types | 2026-12-25 (summarised) | exchange's help |
| Demo trading | https://deltaexchangeindia.freshdesk.com/support/solutions/articles/80001188998-demo-trading-on-delta-exchange-india-a-complete-guide | 2026-12-25 (summarised) | exchange's help |
| Tax on trading profit | https://www.delta.exchange/support/solutions/articles/80001132761-is-there-30-vda-tax-applicable-on-trading-profits- | 2026-12-25 (summarised) | exchange's claim |
| Two tax treatments | https://www.koinx.com/in/crypto-tax-stories/crypto-futures-traders-in-india-are-filing-taxes-under-two-different-systems | 2026-12-25 (summarised) | tax software's article |

## Findings

- **Leverage** differs by coin: 200x on BTC and ETH, 100x on 23 perpetuals, 20x on 169 of 250. The list gives the maximum (`default_leverage`) and the choices on Delta's slider. `initial_margin` and `maintenance_margin` are percentages; the first is always 100 / maximum.
- **Liquidation** is by mark price, when only the maintenance margin is left. Small positions close whole, at no worse than the bankruptcy price. Fee: 0.05% of value on BTC, 0.10% on ETH, up to 1%, plus 18% GST; the list's `isolated_liq_penalty_factor` matches these as a fraction.
- **Funding** is paid at 00:00, 08:00 and 16:00 UTC (5:30 am, 1:30 pm, 9:30 pm IST); 150 coins pay every four hours and one every hour. The ticker's `funding_rate` is in **percent**: SOLUSD showed 0.01, the 0.01% base rate. The `FUNDING:` candle holds the last rate paid.
- **Orders:** limit, market, stop, trailing, bracket, reduce-only, post-only. Our own order number: at most 32 characters, unique among open orders only, and it can be looked up.
- **Keys:** a trading key needs a listed internet address, and only Indian ones are accepted. Order 5 points, look-up 3, of 20,000 each five minutes; cancelling is free.
- **Demo:** its own sign-up and key, API at `https://cdn-ind.testnet.deltaex.org`.
- **`heartbeat` endpoints** cancel orders when the program goes quiet. That would also cancel a protective stop, so do not use them for stops.

## Decision

ADR-261 for paper. Real orders wait for the operator's limits (T-4866).

## Not found

- Whether a trading key can withdraw; whether the demo account needs identity checks.
- Whether funding comes out of the position's margin or the wallet. We take it from the wallet.
- Any tax department ruling on crypto futures. Tax is not modelled.
