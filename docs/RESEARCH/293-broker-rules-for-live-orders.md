# Research 293 — What brokers accept from a retail algo, December 2026

**Question.** Which order types, rates and addresses do Angel One and Kite accept from our own program?

**Sources** (fetched 2026-12-24)
1. Angel One, API changes from 1 April 2026: https://www.angelone.in/news/market-updates/what-s-changing-in-angel-one-s-smartapi-access-from-april-1-2026
2. Zerodha forum, preparing for SEBI's retail algo rules: https://forum.kite.trade/t/preparing-to-comply-with-sebis-retail-algo-rules-static-ip-ratelimits-order-types/15070
3. NSE FAQ on retail algos, 3 November 2025: https://nsearchives.nseindia.com/web/sites/default/files/inline-files/FAQ_Retail_Algo_03112025_NSE.pdf
4. Zerodha, NSE's circular explained: https://zerodha.com/z-connect/general/a-comprehensive-overview-of-nses-circular-on-the-new-retail-algo-trading-framework
5. SmartAPI forum, rate limits by endpoint (a 2024 post): https://smartapi.angelone.in/smartapi/forum/post/16438
6. `smartapi-python` 1.5.5, its README and source, from PyPI

**Findings**
- NSE's FAQ says market orders are not permitted for algos (3). Angel bans market and IOC orders from the API (1). Kite rejects a market order without price protection (2).
- Orders must come from a registered fixed IP address, at both brokers (1, 2). Up to 10 orders a second, a self-written algo needs no exchange registration (4). Our limit is 5.
- Angel's order book may be read once a second; orders 20 a second; quotes 10 a second (5). This is older than the 2026 rules.
- Angel names an NSE share with its series, `SBIN-EQ` (6). A stop is variety `STOPLOSS`, order type `STOPLOSS_LIMIT`, with `triggerprice` (forum posts and the SDK; not tried on a real account).

**Not found.** The unit of `tick_size` in Angel's instrument list: the host was not reachable from here (A-218). Any official figure for order latency.

**Decision.** ADR-238, ADR-239, ADR-240. Real orders wait for a fixed address (T-4546).

**Confidence.** High on market orders and fixed addresses; medium on the rate limits. **Open:** a real stop order on Angel, checked first with one share.
