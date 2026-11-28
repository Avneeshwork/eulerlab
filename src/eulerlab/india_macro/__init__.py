"""India's official macro statistics, stored so a backtest cannot see the future.

CPI, IIP and WPI (and, from the same open API, RBI's monthly tables) come from
MoSPI's eSankhyiki API. That API serves each number as it stands today, with
no date of first publication. So every stored observation carries two times
(ADR-223, research 210):

* `event_time`, the end of the period the number describes, and
* `knowledge_time`, when a reader could first have known it. For a number
  first seen by our own nightly capture, that is when it landed. For a number
  that was already published before capture began, it is the release time the
  official calendar gives (`release.py`), marked `time_basis="rule"`.

The second kind also holds the *revised* value, not the first print. A reader
that must not see revisions asks for `vintage != "backfill_latest"`.

`store.history(series, as_of=...)` and the signals in `signals.py` are the only
read paths, and both take a required `as_of`.
"""
