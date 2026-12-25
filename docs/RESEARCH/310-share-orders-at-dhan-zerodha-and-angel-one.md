# 310 — What do Dhan, Zerodha and Angel One need before they take a share order from our own program?

**Date:** 2026-12-25 · **Confidence:** high for fixed addresses, order fields and charges; medium for Angel One, whose rules partly come from forum posts and a hosting firm. No private answer of any of the three has been seen yet (S-086)

## Sources

All fetched 2026-12-25. "Summarised" means read through a reader that shortens the page.

| Source | URL | Type |
|---|---|---|
| DhanHQ API v2, a full copy of its documents made 2026-04-22 | https://github.com/Kalaiviswa/dhan-api-v2-docs | copy of the broker's docs, read whole. Dhan's own site gave the reader only menus |
| Dhan's own notes for AI tools (order fields, error codes, rate limits) | https://github.com/dhan-oss/dhanhq-skills | broker's own |
| Dhan, addresses that change | https://dhan.co/support/platforms/dhanhq-api/could-you-please-disable-ip-whitelisting-for-my-account-or-provide-an-alternative-solution-that-would-allow-api-access-from-a-dynamic-ip/ | broker's help, summarised |
| Dhan, adding an address | https://dhan.co/support/platforms/dhanhq-api/how-to-add-static-ip-on-dhan-for-placing-the-algo-order-s/ | broker's help, summarised |
| Dhan, sandbox logins | https://dhan.co/support/platforms/dhanhq-api/how-can-i-obtain-dhanhq-sandbox-credentials-sandbox-client-id-and-access-token-to-test-order-apis/ | broker's help, summarised |
| Dhan prices | https://dhan.co/pricing | broker's page, summarised |
| Kite Connect, orders | https://kite.trade/docs/connect/v3/orders/ | broker's docs, summarised |
| Kite Connect, holdings and selling them | https://kite.trade/docs/connect/v3/portfolio/ | broker's docs, summarised |
| Kite Connect questions | https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs | broker's help, summarised |
| Zerodha, fixed address | https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/static-ip | broker's help, summarised |
| Zerodha prices | https://zerodha.com/charge-list | broker's page, summarised |
| `kiteconnect` 5.2.2 | https://github.com/zerodha/pykiteconnect | source read |
| Angel One, changes from 1 April 2026 | https://www.angelone.in/news/market-updates/what-s-changing-in-angel-one-s-smartapi-access-from-april-1-2026 | broker's page, summarised |
| SmartAPI documents | https://smartapi.angelbroking.com/docs | broker's docs, summarised; rate limits not reached |
| SmartAPI fixed address in practice | https://hostethical.com/blog/angel-one-smartapi-static-ip | a hosting firm, secondary |
| Angel One prices | https://www.angelone.in/pricing | broker's page, summarised |
| `smartapi-python` | https://github.com/angel-one/smartapi-python | source read |
| Closing auction from 7 December 2026 | https://zerodha.com/z-connect/updates/changes-to-closing-auction-session-cas-from-december-7-2026 | broker's note, summarised |

## Findings

| | Dhan | Zerodha | Angel One |
|---|---|---|---|
| Cost of the order API | Free | Free for orders; ₹500 a month only for live prices | Free |
| Login | Token for 24 hours, from web.dhan.co, or by code with a PIN and TOTP | On Zerodha's page every day; ends about 6 am | By code with PIN and TOTP; ends at midnight |
| Fixed internet address | Needed to place, change and cancel. Two allowed, one change in 7 days | Same. One change a calendar week | Same, for each app. One address belongs to one app |
| Plain market order | Turned into a limit | Refused without market protection | Not allowed, nor is fill-or-cancel |
| Delivery / same day | `CNC` / `INTRADAY` | `CNC` / `MIS` | `DELIVERY` / `INTRADAY` |
| Stop with a limit | `STOP_LOSS` | `SL` | variety `STOPLOSS`, type `STOPLOSS_LIMIT` |
| Our own number on an order | `correlationId`, 30 characters | `tag`, 20 | `ordertag`, under 20 characters by the docs |
| Practice account | A sandbox with its own login; it does not say how it fills | None | None |
| Delivery brokerage | ₹0 | ₹0 | Lower of ₹20 and 0.1%, at least ₹5 |
| Same-day brokerage | Lower of ₹20 and 0.03% | Lower of ₹20 and 0.03% | Lower of ₹20 and 0.1%, at least ₹5 |
| Charge for selling out of the demat account | ₹12.50 + GST | ₹15.34 with GST | ₹20 + GST |
| If the broker has to close a same-day trade | ₹20 + GST | ₹50 (+ GST) | Brokerage only |

- **A home connection usually has no fixed address.** All three say an order from any other address is refused. Reading works from anywhere. The same address may be used at all three brokers.
- **Selling delivery shares** needs either a DDPI (a one-time form at the broker) or a code from the depository each day. Kite answers 428 without it. Dhan's profile says `ddpi`.
- **Orders last a day.** A stop on delivery shares is gone at the close. Only the brokers' separate "good till triggered" orders last longer.
- **Rate.** Up to 10 orders a second need no registration. Angel One is said to refuse above 9. Ours is 5, for all brokers together.
- **Order books hold only today.**

## Decision

ADR-280, ADR-281. Zerodha and Dhan are the cheaper two for shares. Angel One is the only one that logs in by itself.

## Not found

- What any of the three answers for a real account: the field names are from documents and libraries.
- What Dhan answers when an account holds no shares (A-244).
- How long a Dhan sandbox login lasts, and at what price it fills.
- Whether Angel One keys made before April 2026 can send orders. The hosting firm says a new app is needed.
