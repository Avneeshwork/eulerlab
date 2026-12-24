"""Live prices for charts: one connection per venue, shared by every open chart (ADR-241).

    ticks.py    what a price update is, and the chart's clock
    feeds.py    a socket that stays connected; Angel One, Delta Exchange and Dhan
    options.py  Dhan's option list and access token
    history.py  the venue's own recent candles, to fill a chart before the first tick
    hub.py      who is watching what, and handing each price to them

Read-only. Nothing in this package can send an order.
"""
