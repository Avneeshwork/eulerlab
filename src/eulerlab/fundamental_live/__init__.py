"""fundamental_live: company fundamentals from NSE XBRL filings (ADR-220).

A second fundamentals dataset beside the Screener snapshots in
`eulerlab.fundamentals`, which research keeps using unchanged. This one is
built for the public MarketMatrix site: every number names its source filing
and how it was obtained (``xbrl``, ``derived`` or, where the filings have
nothing, ``screener``). Only `build` and `screener_fill` read Screener data;
the API reads the built table and nothing else.
"""
