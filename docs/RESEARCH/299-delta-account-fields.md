# 299 — What do Delta's private endpoints take and answer?

**Date:** 2026-12-25 · **Confidence:** medium. Orders, brackets, positions and the wallet were seen on the demo exchange with our own key. Payments and liquidations were not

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

## Seen on the demo exchange, 2026-12-25

One run of about 40 signed calls from the Mac, on BTCUSD, with pretend money.

- **A stop order drops its own stop without a word.** An entry with `stop_order_type` and `bracket_stop_loss_price` was accepted, and the answer carried no bracket at all. On a plain limit order both prices are kept.
- **The account starts on cross margin, and the profile does not tell.** With cross margin one position can use the whole wallet. `PUT /v2/users/margin_mode` changes it and answers with the new mode, or `same_margin_mode` when nothing changes. `margin_mode` in `GET /v2/profile` said "cross" before, during and after two changes. The one on each order was right. Without `subaccount_user_id` the request answers "bad schema", though Delta's own client treats that field as optional; the example in the [global API page](https://docs-global.delta.exchange/) (read 2026-12-25) sends both, as text.
- **`default_leverage` is not the maximum there.** It says 10 where Delta takes 200 (`max_leverage_exceeded`, `max_leverage` 200). `initial_margin` is 0.5, and 100 / 0.5 = 200. On the real exchange both ways give the same number for all 85 perpetuals.
- **Our own order number** finds waiting, filled and cancelled orders. An unknown one answers 400 `order_not_found`. A second use answers 400 `duplicate_client_order_id`.
- **A stop or target on a position** comes back with `bracket_order` and `reduce_only` true. Adding the target left the stop in place, and each moves by itself with `PUT /v2/orders`.
- **Too large an order** answers `risk_limits_breached` with `max_allowed_order_size`.
- **An empty list** of positions can come back with no `result`.
- A price off the listed step was accepted. We round to the step all the same.

## Decision

ADR-265. The page needs `make delta-demo-check` to pass before real money can be switched on, because of the list below.

## Not found

- Whether stops vanish when the position closes. The check looks at it.
- Whether the real exchange also drops the stop of a stop order. The code looks after every order, on both.
- The full list of payment names (A-243), and whether `amount` is negative for a charge.
