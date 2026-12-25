# 298 — What do Delta's private endpoints take and answer?

**Date:** 2026-12-25 · **Confidence:** medium. Field names come from documents and other people's code. None has been seen in an answer to our own key

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| API documentation, whole page in two parts | https://docs.delta.exchange/ | 2026-12-25 (through a summarising reader) | exchange's docs |
| API definition | https://docs.delta.exchange/api/swagger_v2.json | 2026-12-25 (summarised; cut off in `CreateOrderRequest`) | exchange's docs |
| Its own Python client, 1.0.14 | https://pypi.org/project/delta-rest-client/ | 2026-12-25 | source read whole |
| ccxt's Delta adapter | https://raw.githubusercontent.com/ccxt/ccxt/master/python/ccxt/delta.py | 2026-12-25 | open-source code, with sample answers |
| The demo exchange itself | https://cdn-ind.testnet.deltaex.org | 2026-12-25, from the Mac | public answers, and one refusal |

## Findings

- **Order:** `stop` and `target` can ride on the order as `bracket_stop_loss_price` and `bracket_take_profit_price`. Delta places them when it fills.
- **Position:** `POST /v2/orders/bracket` puts a stop or target on an open position and covers all of it. One bracket for a position.
- **Order states:** `open`, `pending` (a stop that waits), `closed`, `cancelled`. Our own order number is unique among open orders only, so a look-up that finds nothing is checked against the history too.
- **Position:** `size` (negative when short), `entry_price`, `margin`, `liquidation_price`, `realized_funding`.
- **Wallet:** `balance`, `available_balance`. Payments carry `transaction_type`, `amount`, `created_at`, `uuid`.
- **Leverage** belongs to the coin in the account, not to the order.
- **The demo exchange differs:** BTCUSD is product 84 with a price step of 0.1, at most 5,000 contracts and $10,000 at full leverage. The real one has its own numbers, so each account asks its own exchange.
- **A key works only from its listed addresses.** The Mac's was not listed: `ip_not_whitelisted_for_api_key`, with the address in the answer.

## Decision

ADR-264. The page needs `make delta-demo-check` to pass before real money can be switched on, because of the list below.

## Not found

- What a look-up by our own number answers for a finished or unknown order.
- Whether changing one half of a bracket keeps the other, and whether stops vanish when the position closes. The check looks at both.
- The full list of payment names (A-241), and whether `amount` is negative for a charge.
- Whether Delta can answer that an order number is a duplicate, and in what words.
