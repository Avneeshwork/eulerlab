"""Which day a price is from, said right (ADR-287).

On Saturday 26 December 2026, after a holiday on Friday, a desk said "आज गिरा है" of a fall on
Thursday, three times. A lookup had given the price without its day. Every price now carries
one, the model is told the days in words (`told`), and `right` corrects in code what is still
said wrong: a price move put on a day when the market never opened.
"""

from __future__ import annotations

import re
from datetime import date, datetime

from eulerlab.assistant import hindi

_LETTER = r"[\w\u0900-\u097f]"
_MOVED = re.compile(
    r"\b(?:f[ae]ll(?:en|s|ing)?|rose|risen|(?:up|down)\s+(?:by\s+|about\s+|around\s+)?[\d₹]|drop(?:ped|s)"
    r"|gain(?:ed|s)|lost|slip(?:ped|s)|jump(?:ed|s)|(?:closed|ended)\s+at|gir[aie]\w*|chadh?[aie]\w*"
    r"|badh?[aie]\w*|price|bhaa?v|daam|keemat)\b|गिर[ाीे]|गिरावट|चढ़[ाीे]|बढ़[ाीे]|बढ़त|तेज़ी|भाव|दाम|मूल्य|कीमत"
    r"|[-+\u2212\u2011\u2013]\s?\d[\d.]*\s*(?:%|per ?cent|परसेंट|प्रतिशत)",
    re.IGNORECASE,
)
_SHUT = re.compile(
    r"\b(?:closed (?:today|yesterday|for|on)|(?:is|was|were|are) (?:also )?(?:closed|shut)|holiday|band|chhutti"
    r"|did(?: not|n't) (?:open|trade)|no trading|if|will)\b|बंद (?:है|था|रह)|छुट्टी|अगर|(?:ेगा|ेगी|ेंगे)\b",
    re.IGNORECASE,
)
_ELSEWHERE = re.compile(
    r"\b(?:crypto\w*|bitcoin|btc|ethereum|eth|solana|xrp|dogecoin|coins?|gold|silver|crude|oil|dollar|euro|yen"
    r"|pound|s&p|nasdaq|dow|wall street|us|american?|nikkei|ftse|hang seng|inflation|repo|cpi|gdp)\b"
    r"|बिटकॉइन|क्रिप्टो|सोना|सोने|चाँदी|डॉलर|अमेरिक|नैस्डैक|महंगाई",
    re.IGNORECASE,
)
"""Markets with other days than NSE's, and figures that are no price."""
_SPLIT = re.compile(
    r"(?<=[.!?।;])\s+|\n+|,\s+(?!\d)|\s+(?=(?:and|but|while|aur|lekin|और|लेकिन|मगर)\s)"
)
_DATED = re.compile(
    r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|वार\b|\blast (?:session|trading)\b|पिछले",
    re.IGNORECASE,
)


def newest() -> date | None:
    """The day of the newest NSE closes held."""
    from eulerlab import market_context

    rows = market_context.indices().get("Nifty 50") or []
    return rows[-1].day if rows else None


def told(now: datetime, last: date | None, shut: str) -> str:
    """The days in words, for a model. `shut` says why yesterday was closed, or is empty."""
    if last is None or last >= now.date():
        return shut
    ago = (now.date() - last).days
    name = f"{last:%A} {last.day} {last:%B}"
    return (
        f"{shut + ' ' if shut else ''}The newest NSE closing prices are from {name}, "
        f"{'yesterday' if ago == 1 else f'{ago} days ago'}: a change on the day is that day's change. Say "
        f"{'yesterday' if ago == 1 else f'on {last:%A}'}, never today, for it."
    )


def _put(text: str, word: str, last: date, today: date) -> str:
    """`text` with "today" or "yesterday" made the day meant."""
    near = (today - last).days < 7
    if word == "en":
        name = f"{last:%A}" if near else f"{last.day} {last:%B}"

        def said(found: re.Match[str]) -> str:
            whole = f"{name}'s" if found[2] else f"on {name}"
            return whole[0].upper() + whole[1:] if found[1][0].isupper() else whole

        return re.sub(
            r"\b(today|yesterday)(['\u2019]s)?(?![\w'\u2019])", said, text, flags=re.IGNORECASE
        )
    if word == "hi":
        name = hindi._DAYS[f"{last:%A}"] if near else f"{last.day} {hindi._MONTHS[f'{last:%B}']}"
        return re.sub(
            rf"(?<!{_LETTER})(?:आज|कल)(?!{_LETTER})(?:\s+(का|की|के|भी|तक|से)(?!{_LETTER}))?",
            lambda m: f"{name} {m[1] or 'को'}",
            text,
        )
    name = f"{last:%A}" if near else f"{last.day} {last:%B}"
    return re.sub(
        r"\b(?:aa?j|kal)\b(?:\s+(ka|ki|ke|bhi|tak|se)\b)?",
        lambda m: f"{name} {m[1] or 'ko'}",
        text,
        flags=re.IGNORECASE,
    )


_WORDS = {
    "en": {0: r"\btoday\b", 1: r"\byesterday\b"},
    "hi": {0: rf"(?<!{_LETTER})आज(?!{_LETTER})", 1: rf"(?<!{_LETTER})कल(?!{_LETTER})"},
    "hinglish": {0: r"\baa?j\b", 1: r"\bkal\b"},
}


def right(text: str, now: datetime, last: date | None, opened_today: bool) -> str:
    """`text` with no NSE price move put on a day the market did not trade.

    Read a clause at a time: "the market is closed today" stays, and the "today" beside a move
    becomes the day of the newest closes. Once today's session has opened, "today" stays."""
    if last is None:
        return text
    ago = (now.date() - last).days
    wrong = [back for back in (0, 1) if back != ago and not (back == 0 and opened_today)]
    parts = re.split(f"({_SPLIT.pattern})", text, flags=re.IGNORECASE)
    if ago <= 0 or not wrong or not parts:
        return text
    # "Today, Nifty fell": a clause of a word or two belongs with the next.
    joined: list[str] = []
    for i in range(0, len(parts), 2):
        piece, gap = parts[i], parts[i + 1] if i + 1 < len(parts) else ""
        if joined and len(joined[-1].split()) <= 2 and joined[-1].rstrip(" ").endswith(","):
            joined[-1] += piece + gap
        else:
            joined.append(piece + gap)
    out = []
    for clause in joined:
        if _MOVED.search(clause) and not _SHUT.search(clause) and not _ELSEWHERE.search(clause):
            for script, words in _WORDS.items():
                if any(re.search(words[back], clause, re.IGNORECASE) for back in wrong):
                    if _DATED.search(clause):
                        continue
                    clause = _put(clause, script, last, now.date())
        out.append(clause)
    return "".join(out)
