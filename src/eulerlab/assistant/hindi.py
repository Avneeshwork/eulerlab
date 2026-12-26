"""Hindi and Hinglish: which one a question is in, what it says, and how to answer it (ADR-270).

    question ─► language()   "hi" (Devanagari), "hinglish" (Hindi in English letters), "en", or
                             "" when the words do not say ("2023?")
             ─► english()    its everyday words in English, so that the answers our own code
                             gives (`everyday`) know it. The model reads the question itself.
             ─► rule()       the line that tells a model which language to answer in
    fixed English answer ─► say()   the same in the asker's language, or "" when it has no
                             fixed form, and then a model words it

The word list covers what is asked of a trading desk every day. It is not a translator: a word
it does not know is left as it is, and then no ready answer is given (ADR-267).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import Any

HI, HINGLISH, EN = "hi", "hinglish", "en"
SCRIPT = re.compile(r"[\u0900-\u097f]")

_SURE = re.compile(
    r"\b(?:kya|kyaa|hai|hain|haii|kaise|kaisa|kaisi|kitn[aeiy]|kaun|kon|kauns[aei]|kons[aei]|mer[aei]"
    r"|hamar[aei]|aaj|abhi|nahi|nahin|nhi|sabse|zyada|jyada|jada|zada|kyu|kyun|kyon|batao|bataiye"
    r"|bataye|batana|dikhao|karo|karna|raha|rahe|rahi|rha|rhe|rhi|ach+[aei]|ach+h[aei]|kharab|mein"
    r"|kab|kuch|kuchh|hua|hui|gaya|gayi|wal[aei]|mujhe|mujhko|tumhar[aei]|aapk[aei]|apn[aei]|yeh|woh|kaha"
    r"|kahan|pais[ae]|lagao|chhutti|chutti|khul[aei]|khulega|bandh|nuks+aa?n|faa?yda|faida|munafa"
    r"|gir[aei]|badh[aei]|sasta|mehn?ga|kharid\w*|bech\w*|samjha\w*|matlab|thoda|bahut|accha|ka|ki|ke|ko|tha|thi|kar|kal|aur|bhi"
    r"|toh|ye|wo|chal|bata|tum|aap|bhai|yaar|agar|koi|haft[ae]|mahin[ae]|saal|baj[ae])\b",
    re.IGNORECASE,
)
_MAYBE = re.compile(
    r"\b(?:se|ne|me|mai|main|ho|hu|hun|to|par|pe|band|de|di|hum|jo|na|ji|kam|ya)\b",
    re.IGNORECASE,
)
"""Hindi words that are also spelled like English ones, or like names. Two are needed, and
no plainly English word beside them."""
_ENGLISH = re.compile(
    r"\b(?:the|is|do|what|which|how|why|when|where|who|does|did|was|were|are|my|your|our|should|would|could"
    r"|can|show|tell|give|explain|and|or|of|for|with|have|has|had|this|that|it|if|an?|there|any)\b",
    re.IGNORECASE,
)


def language(text: str) -> str:
    """The language a text is in, or "" when its words are only names and numbers."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(bool(SCRIPT.match(c)) for c in letters) >= 0.25 * len(letters):
        return HI
    sure, maybe = len(_SURE.findall(text)), len(_MAYBE.findall(text))
    plain = len(_ENGLISH.findall(text))
    if sure and sure + maybe > plain / 2:
        return HINGLISH
    if plain or maybe < 2:
        return EN if plain else ""
    return HINGLISH


_WISH = (
    (HINGLISH, re.compile(r"\bhinglish\b", re.IGNORECASE)),
    (HI, re.compile(r"\b(?:in|only|speak|use) (?:simple )?hindi\b|हिंदी में|हिन्दी में", re.IGNORECASE)),
    (EN, re.compile(r"\b(?:in|only|speak|use) (?:simple )?english\b|\benglish me(?:in)?\b|अंग्रेज़?ी में", re.IGNORECASE)),
)  # fmt: skip
"""A language asked for by name wins over the one it was asked in."""


def of_talk(turns: Sequence[Mapping[str, Any]]) -> str:
    """The language to answer in: the one asked for, else the last question's, or the one
    before it when that is only a name or a year."""
    for turn in reversed(turns):
        if turn.get("role") != "user":
            continue
        said = str(turn.get("content") or "")
        wished = next((tongue for tongue, wish in _WISH if wish.search(said)), "")
        if found := wished or language(said):
            return found
    return EN


# --- the question, in English words -----------------------------------------------------

_BAZAAR = r"baa?zaa?r|बाज़ार|बाज़ार|बाजार|मार्केट|मार्किट"
_WORDS: tuple[tuple[str, str], ...] = (
    # Whole phrases first: their words mean something else alone.
    (r"(?:tum |aap )?kya kar (?:rahe|rhe|rahi|raha) (?:ho|hai|hain)|(?:तुम |आप )?क्या कर (?:रहे|रही) (?:हो|हैं)", "what are you doing"),
    (r"(?:tum |aap )?kya karte (?:ho|hai|hain)|(?:तुम |आप )?क्या करते (?:हो|हैं)", "what do you do"),
    (r"(?:tum |aap )?(?:kaun|kon) (?:ho|hai|hain)|(?:तुम |आप )?कौन (?:हो|हैं)", "who are you"),
    (r"(?:tum |aap )?kaise (?:ho|hain)|(?:तुम |आप )?कैसे (?:हो|हैं)", "how are you"),
    (r"(?:tumhar[aei]|aapk[aei]|तुम्हार[ाेी]|आपक[ाेी]) (?:kaa?m|काम)", "your work"),
    (r"kuch+h? (?:atka|phasa|ruka)|कुछ (?:अटका|फंसा|फँसा|रुका)", "anything stuck"),
    (r"sab ?se (?:zyada|jyada|jada|zada|adhik|bada|badi|bade|high)|सबसे (?:ज़्यादा|ज़्यादा|ज्यादा|अधिक|बड़[ाेी]|बड़[ाेी])", "most"),
    (r"sab ?se (?:ac+h+[aei]|badhiy?a|behtar|best|top)|सबसे (?:अच्छ[ाेी]|बढ़िया|बढ़िया|बेहतर|बेस्ट)", "best"),
    (r"sab ?se (?:kharab|bur[aei]|bekar|gand[aei]|worst)|सबसे (?:खराब|ख़राब|ख़राब|बुर[ाेी]|बेकार)", "worst"),
    (r"sab ?se kam|सबसे कम", "least"),
    (r"kya hot[aei] hai|ka matlab(?: kya hai)?|kya matlab hai|kise ka?he?te hain|क्या होत[ाेी] है|का मतलब(?: क्या है)?|किसे कहते हैं", "what is"),
    (r"(?:mujhe )?kya decide karna(?: hai)?|(?:मुझे )?क्या (?:डिसाइड|तय) करना(?: है)?", "what is waiting for me"),
    (r"is (haft|mahin|saal)[ae]?|इस (हफ़्त|हफ्त|महीन|साल)[ाे]?", "this"),
    (r"ka?u?o?n ?s[aei]|कौन ?-?स[ाेी]|kis|किस|kau?n|kon|कौन", "which"),
    (r"aa?j|आज", "today"),
    (r"abhi|अभी", "now"),
    (_BAZAAR, "market"),
    (r"khul[aei]|khulegaa?|khulegi|khult[aei]|खुल[ाेी]|खुलेग[ाी]|खुलत[ाेी]|ओपन", "open"),
    (r"bandh?|बंद|बन्द|क्लोज़?", "closed"),
    (r"ch+h?utt?iy?an?|ch+h?utt?i|avkash|छुट्टी|छुट्टियाँ|छुट्टियां|अवकाश|हॉलिडे", "holiday"),
    (r"agl[aei]|अगल[ाेी]", "next"),
    (r"kab|कब", "when"),
    (r"pich+h?l[aei] saal|पिछल[ाेी] साल", "last year"),
    (r"kama(?:ya|yi|ye|ta|ti)|कमाया|कमाई की|कमाए", "earned"),
    (r"haft[ae]|हफ़्त[ाे]|हफ्त[ाे]", "week"),
    (r"mahin[ae]|महीन[ाे]", "month"),
    (r"saal|साल", "year"),
    (r"badh(?:ega|egi|e|ne)|upar ja(?:ega|yega|ye|e)|बढ़(?:ेगा|ेगी|े|ने)|बढ़(?:ेगा|ेगी|े|ने)|ऊपर जाएगा", "rise"),
    (r"badh[ai]|बढ़[ाी]|बढ़[ाी]|chadh[ai]|चढ़ा|चढ़ा", "rose"),
    (r"gir[ai]|गिर[ाी]", "fell"),
    (r"atk[aei]|phas[aei]|fas[aei]|ruk[aei]|अटक[ाेी]|फंस[ाेी]|फँस[ाेी]|रुक[ाेी]", "stuck"),
    (r"koi|kuch+h?|कोई|कुछ", "any"),
    (r"kyu|kyun|kyon|क्यों|क्यूँ|क्यूं|क्यू", "why"),
    (r"kais[aei]|कैस[ाेी]", "how"),
    (r"kitn[aeiy]|कितन[ाेी]", "how much"),
    (r"namaste|namaskar|नमस्ते|नमस्कार|हेलो|हैलो|हाय", "hello"),
    (r"mer[aei]|hamar[aei]|apn[aei]|मेर[ाेी]|हमार[ाेी]|अपन[ाेी]", "my"),
    (r"strategiyan|strategy|स्ट्रैटे?जी|स्ट्रेटे?जी|रणनीति", "strategy"),
    (r"रिटर्न्?स?", "return"),
    (r"munaa?fa|faa?yda|faida|kamaa?i|मुनाफ[ाे]|मुनाफ़[ाे]|फायद[ाे]|फ़ायद[ाे]|लाभ|कमाई|प्रॉफिट", "profit"),
    (r"nuks+aa?n|ghaa?ta|ghate|नुकसान|नुक़सान|घाट[ाे]|लॉस", "loss"),
    (r"पेपर", "paper"),
    (r"बुक्स", "books"),
    (r"बुक", "book"),
    (r"पोर्टफोलियो", "portfolio"),
    (r"निफ्टी|निफ़्टी", "nifty"),
    (r"बैंक", "bank"),
    (r"विक्स", "vix"),
    (r"शेयर|स्टॉक", "stock"),
    (r"bhaa?v|daa?m|kee?mat|भाव|दाम|कीमत|क़ीमत|प्राइस", "price"),
    (r"डेटा|डाटा", "data"),
    (r"एजेंट्?स?", "agents"),
    (r"(?:chal|चल) ?(?:rah[aei]|rh[aei]|रह[ाेी])", "doing"),
)  # fmt: skip
_DROP = re.compile(
    r"^(?:hain?|he|h|ho|hu|hun|tha|thi|the|hua|hui|hue|rah[aei]|rh[aei]|gay[aei]|ko|ka|ki|ke|me|mein|main|mai"
    r"|par|pe|se|ne|wal[aei]|na|toh?|bhi|bata(?:o|iye|ye|na|do)?|dikha(?:o|iye|do)?|do|dijiye|please|yaar|bhai"
    r"|ji|sir|kya|diy[aei]|di|kiy[aei]|kar|mujhe|zara|jara|ek|ya|aur"
    r"|है|हैं|हो|हूँ|हूं|था|थी|थे|हुआ|हुई|हुए|रहा|रही|रहे|गया|गई|गए|को|का|की|के|में|मे|पर|पे|से|ने|वाला|वाली|वाले"
    r"|ना|तो|भी|बताओ|बताइए|बताइये|बताना|बता|दिखाओ|दिखाइए|दो|दीजिए|प्लीज|जी|भाई|यार|सर|क्या|दिया|दी|किया|कर|मुझे|ज़रा|जरा|एक|या|और)$"
)
_PAST = re.compile(
    r"(?:^|\s)(?:tha|thi|the|hua|hui|gir[aei]|badh[aei]|था|थी|थे|हुआ|हुई|गिर[ाेी]|बढ़[ाेी]|बढ़[ाेी])(?=\s|$)"
)
_EDGE = r"(?<![\w\u0900-\u097f]){}(?![\w\u0900-\u097f])"
_TABLE = tuple((re.compile(_EDGE.format(f"(?:{hindi})")), word) for hindi, word in _WORDS)
_KAL = re.compile(_EDGE.format("(?:kal|कल)"))
_PE = re.compile(r"(?<= ka )pe\b|(?<=का )(?:पीई|पी ई)")
"""After "ka" it is a stock's P/E. Alone it is "on"."""
_FIRST = ("when", "why", "how much", "how", "which", "what is", "what")


def english(question: str) -> str:
    """The question with its everyday Hindi words in English and its small words dropped; as
    it was when it is not Hindi. "aaj market band hai kya" is "today market closed"."""
    if language(question) not in (HI, HINGLISH):
        return question
    text = " ".join(re.sub(r"[?।!,]+", " ", question).lower().split())
    past = _PAST.search(text) is not None
    text = _KAL.sub("yesterday" if past else "tomorrow", text)
    text = _PE.sub("p/e", text)
    for pattern, word in _TABLE:
        # Marked, so that "what do you do" does not lose its "do" to the Hindi "do", give.
        text = pattern.sub(partial(_marked, word), text)
    words = [
        w.replace("_", " ").strip() if w[0] == "_" else roman(w)
        for w in text.split()
        if not _DROP.match(w)
    ]
    # English says the time last: "aaj nifty kitna hai" is "how much nifty today".
    words.sort(key=lambda w: w in ("today", "tomorrow", "yesterday", "now"))
    # English asks first and Hindi last: "market kab khulega" is "when market open".
    said = " ".join(words)
    lead = next((w for w in _FIRST if re.search(rf"\b{w}\b", said)), "")
    if lead:
        rest = " ".join(re.sub(rf"\b{lead}\b", " ", said).split())
        # "TCS ka price kitna hai" is "TCS price": the price is the whole question.
        said = rest if lead == "how much" and "price" in words else f"{lead} {rest}"
    return said


def _marked(word: str, found: re.Match[str]) -> str:
    return f" _{word.replace(' ', '_')}{_span(found)} "


def _span(found: re.Match[str]) -> str:
    """The week, month or year in "is mahine", this month."""
    said = next((g for g in found.groups() if g), "")
    if not said:
        return ""
    return "_week" if said[0] in "hह" else "_month" if said[0] in "mम" else "_year"


# A company's name in Devanagari, in English letters: near enough to find it by its sounds
# (`telegram_words.names_like`).
_LETTERS = {
    "डब्ल्यू": "w", "क्यू": "q", "एफ": "f", "एच": "h", "एल": "l", "एम": "m", "एन": "n",
    "एस": "s", "एक्स": "x", "आई": "i", "आर": "r", "बी": "b", "सी": "c", "डी": "d", "जी": "g",
    "जे": "j", "के": "k", "पी": "p", "टी": "t", "यू": "u", "वी": "v", "वाई": "y", "ए": "a",
    "ई": "e", "ओ": "o",
}  # fmt: skip
_SPELLED = re.compile(rf"(?:{'|'.join(sorted(_LETTERS, key=len, reverse=True))}){{2,}}")
_ONE = re.compile("|".join(sorted(_LETTERS, key=len, reverse=True)))
_SOUNDS = dict(
    zip(
        "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहअआइईउऊऋएऐओऔऑािीुूृेैोौॉंँ",
        [
            "k",
            "kh",
            "g",
            "gh",
            "n",
            "ch",
            "chh",
            "j",
            "jh",
            "n",
            "t",
            "th",
            "d",
            "dh",
            "n",
            "t",
            "th",
            "d",
            "dh",
            "n",
            "p",
            "f",
            "b",
            "bh",
            "m",
            "y",
            "r",
            "l",
            "v",
            "sh",
            "sh",
            "s",
            "h",
            "a",
            "a",
            "i",
            "i",
            "u",
            "u",
            "ri",
            "e",
            "ai",
            "o",
            "au",
            "o",
            "a",
            "i",
            "i",
            "u",
            "u",
            "ri",
            "e",
            "ai",
            "o",
            "au",
            "o",
            "n",
            "n",
        ],
        strict=True,
    )
)
_CONSONANT = re.compile(r"[\u0915-\u0939]")


def roman(word: str) -> str:
    """A Devanagari word in English letters: टीसीएस is "tcs", टाटा is "tata"."""
    if not SCRIPT.search(word):
        return word
    if _SPELLED.fullmatch(word):
        return _ONE.sub(lambda found: _LETTERS[found[0]], word)
    word = word.replace("\u093c", "")
    out = []
    for i, letter in enumerate(word):
        out.append(_SOUNDS.get(letter, "" if SCRIPT.match(letter) else letter))
        # A consonant carries an "a" unless a vowel sign, a halant or the word's end follows.
        if _CONSONANT.match(letter) and i + 1 < len(word) and _CONSONANT.match(word[i + 1]):
            out.append("a")
    return "".join(out)


# --- the answer, in their language ------------------------------------------------------

_RULES = {
    HI: "The last question is in Hindi. Write the whole answer in simple everyday Hindi, in Devanagari script, however the data or earlier answers are written. Keep names of strategies, stocks and indices, and words such as Sharpe, P/E, strategy and return, in English letters. Use the digits 0 to 9.",
    HINGLISH: "The last question is in Hinglish. Write the whole answer in Hinglish as people text it in India: Hindi sentences in English letters, never Devanagari, with the usual English words for trading, however the data or earlier answers are written.",
    EN: "Answer in English, whatever language earlier turns are in.",
}


def rule(turns: Sequence[Mapping[str, Any]]) -> str:
    """Which language to answer in, or "" when all of it is in English."""
    spoken = {language(str(t.get("content") or "")) for t in turns if t.get("role") == "user"}
    return _RULES[of_talk(turns)] if spoken & {HI, HINGLISH} else ""


_DAYS = {
    "Monday": "सोमवार", "Tuesday": "मंगलवार", "Wednesday": "बुधवार", "Thursday": "गुरुवार",
    "Friday": "शुक्रवार", "Saturday": "शनिवार", "Sunday": "रविवार",
}  # fmt: skip
_MONTHS = {
    "January": "जनवरी", "February": "फ़रवरी", "March": "मार्च", "April": "अप्रैल", "May": "मई",
    "June": "जून", "July": "जुलाई", "August": "अगस्त", "September": "सितंबर",
    "October": "अक्टूबर", "November": "नवंबर", "December": "दिसंबर",
}  # fmt: skip
_DATE = rf"((?:{'|'.join(_DAYS)}) \d+ (?:{'|'.join(_MONTHS)}))"
_WHY = r"(?:an NSE (holiday)(?: \(([^)]*)\))?|a ((?:Satur|Sun)day))"


def _why(found: Sequence[str | None], script: str) -> str:
    holiday, name, weekend = found
    if weekend:
        return weekend if script == HINGLISH else _DAYS[weekend]
    named = f" ({name})" if name else ""
    return f"NSE ki chhutti{named}" if holiday and script == HINGLISH else f"NSE की छुट्टी{named}"


_BOOK = r"([^\n]+) \(book (\d+)\): (\S+), ([+-]\S+%)\.?"
_END_WORDS = {
    "best": ("sabse achha", "सबसे अच्छा"), "worst": ("sabse kharab", "सबसे खराब"),
    "smallest": ("sabse chhota", "सबसे छोटा"), "largest": ("sabse bada", "सबसे बड़ा"),
    "most": ("sabse zyada", "सबसे ज़्यादा"), "fewest": ("sabse kam", "सबसे कम"),
}  # fmt: skip
_TIMES = {"day": ("din", "दिन"), "week": ("hafte", "हफ़्ते"), "month": ("mahine", "महीने")}
_PARTS = (
    (r"(-?[\d.]+%) a year after costs", r"kharche ke baad saal ka \1", r"ख़र्चे के बाद साल का \1"),
    (r"worst fall (\d+%)", r"sabse badi giravat \1", r"सबसे बड़ी गिरावट \1"),
    (r"(\d+%) of trades won", r"\1 trades faayde mein", r"\1 ट्रेड फ़ायदे में"),
    (r"([\d,]+) trades\b(?! )", r"\1 trades", r"\1 ट्रेड"),
    (r"tested (\w+ \d{4}) to (\w+ \d{4})", r"test \1 se \2 tak", r"टेस्ट \1 से \2 तक"),
)


def _figures(text: str, hindi: int) -> str:
    for part in _PARTS:
        text = re.sub(part[0], part[1 + hindi], text)
    return text


_Say = Callable[[Sequence[Any], str], tuple[str, str]]
"""From what a sentence holds to (Hinglish, Hindi)."""
_SENTENCES: tuple[tuple[str, _Say], ...] = (
    (r"(Yes|No)\.", lambda g, _: ("Haan.", "हाँ।") if g[0] == "Yes" else ("Nahi.", "नहीं।")),
    (rf"The market is closed today, {_DATE}: it is {_WHY}\.",
     lambda g, s: (f"Aaj, {g[0]}, market band hai: {_why(g[1:], s)} hai.", f"आज, {g[0]}, मार्केट बंद है: {_why(g[1:], s)} है।")),
    (rf"It opens next on {_DATE} at 09:15\.",
     lambda g, _: (f"Agli baar {g[0]} ko 09:15 baje khulega.", f"अगली बार {g[0]} को 09:15 बजे खुलेगा।")),
    (rf"The market is not open yet\. Today, {_DATE}, is a trading day: it opens at 09:15, in (.+?), and closes at 15:30\.",
     lambda g, _: (f"Market abhi khula nahi hai. Aaj, {g[0]}, trading day hai: 09:15 baje khulega ({g[1]} baaki) aur 15:30 baje band hoga.",
                   f"मार्केट अभी खुला नहीं है। आज, {g[0]}, ट्रेडिंग का दिन है: 09:15 बजे खुलेगा ({g[1]} बाकी) और 15:30 बजे बंद होगा।")),
    (r"The market is open now\. It closes at 15:30, in (.+?)\.",
     lambda g, _: (f"Market abhi khula hai. 15:30 baje band hoga ({g[0]} baaki).", f"मार्केट अभी खुला है। 15:30 बजे बंद होगा ({g[0]} बाकी)।")),
    (rf"The market has closed for the day: {_DATE} was a trading day until 15:30\.",
     lambda g, _: (f"Aaj ka market band ho chuka hai: {g[0]} ko 15:30 baje tak trading thi.", f"आज का मार्केट बंद हो चुका है: {g[0]} को 15:30 बजे तक ट्रेडिंग थी।")),
    (rf"{_DATE} (is|was) a trading day, 09:15 to 15:30\.",
     lambda g, _: (f"{g[0]} ko market {'khula tha' if g[1] == 'was' else 'khulega'}, 09:15 se 15:30.",
                   f"{g[0]} को मार्केट {'खुला था' if g[1] == 'was' else 'खुलेगा'}, 09:15 से 15:30।")),
    (rf"The market (is|was) closed on {_DATE}: it (?:is|was) {_WHY}\.",
     lambda g, s: (f"{g[1]} ko market band {'tha' if g[0] == 'was' else 'rahega'}: {_why(g[2:], s)}.",
                   f"{g[1]} को मार्केट बंद {'था' if g[0] == 'was' else 'रहेगा'}: {_why(g[2:], s)}।")),
    (rf"The next NSE holiday is {_DATE}: (.+?)\.",
     lambda g, _: (f"NSE ki agli chhutti {g[0]} ko hai: {g[1]}.", f"NSE की अगली छुट्टी {g[0]} को है: {g[1]}।")),
    (r"NSE's list for (\d{4}) has no more holidays\. The list for (\d{4}) is not held here yet \(`make holidays` fetches it\)\.",
     lambda g, _: (f"{g[0]} mein NSE ki ab koi chhutti baaki nahi hai. {g[1]} ki list abhi yahan nahi hai (`make holidays` se aati hai).",
                   f"{g[0]} में NSE की अब कोई छुट्टी बाकी नहीं है। {g[1]} की सूची अभी यहाँ नहीं है (`make holidays` से आती है)।")),
    (r"NSE's holiday list for (\d{4}) is not held here yet, so I cannot rule out a holiday \(`make holidays` fetches it\)\.",
     lambda g, _: (f"{g[0]} ki NSE holiday list abhi yahan nahi hai, isliye chhutti ho bhi sakti hai (`make holidays` se aati hai).",
                   f"{g[0]} की NSE छुट्टियों की सूची अभी यहाँ नहीं है, इसलिए छुट्टी हो भी सकती है (`make holidays` से आती है)।")),
    (r"NSE trades from 09:15 to 15:30 India time on trading days\.",
     lambda *_: ("NSE trading ke din 09:15 se 15:30 tak khulta hai.", "NSE ट्रेडिंग के दिन 09:15 से 15:30 तक खुलता है।")),
    (rf"It is {_DATE} (\d{{4}}), (\d\d:\d\d) in India\.",
     lambda g, _: (f"India mein abhi {g[0]} {g[1]}, {g[2]} baje hain.", f"भारत में अभी {g[0]} {g[1]}, {g[2]} बजे हैं।")),
    (r"((?:Nifty|India VIX)[\w &]*): ([\d,.]+) now, ([+-][\d.]+%) on the last close\.",
     lambda g, _: (f"{g[0]} abhi {g[1]} par hai, pichhle close se {g[2]}.", f"{g[0]} अभी {g[1]} पर है, पिछले क्लोज़ से {g[2]}।")),
    (rf"((?:Nifty|India VIX)[\w &]*): ([\d,.]+) at the close of {_DATE}, ([+-][\d.]+%) on the day\.",
     lambda g, _: (f"{g[0]}: {g[2]} ko {g[1]} par band hua, us din {g[3]}.", f"{g[0]}: {g[2]} को {g[1]} पर बंद हुआ, उस दिन {g[3]}।")),
    (r"All your paper books: (\S+) from (\S+) put in, (\S+) \((\S+)\)",
     lambda g, _: (f"Aapki saari paper books: {g[1]} lagaye the, abhi {g[0]} hain, yaani {g[2]} ({g[3]}).",
                   f"आपकी सारी पेपर बुक्स: {g[1]} लगाए थे, अभी {g[0]} हैं, यानी {g[2]} ({g[3]})।")),
    (rf"(Best|Worst)(?: of your paper books, still running)?(?: is|:) {_BOOK}",
     lambda g, _: (f"Sabse {'achhi' if g[0] == 'Best' else 'kharab'} paper book: {g[1]} (book {g[2]}): {g[3]}, {g[4]}.",
                   f"सबसे {'अच्छी' if g[0] == 'Best' else 'खराब'} पेपर बुक: {g[1]} (book {g[2]}): {g[3]}, {g[4]}।")),
    (_BOOK, lambda g, _: (f"{g[0]} (book {g[1]}): {g[2]}, {g[3]}",) * 2),
    (r"You have no active paper books\.", lambda *_: ("Aapki koi paper book chalu nahi hai.", "आपकी कोई पेपर बुक चालू नहीं है।")),
    (r"([^\n]+) has the (\w+) (Sharpe|annual return|fall|win rate|trades)( \([^)]*\))? of the (\d+) backtested strategies compared: ([^\n]+)\.",
     lambda g, _: (f"{g[4]} backtested strategies mein {_END_WORDS[g[1]][0]} {g[2]} {g[0]} ka hai: {_figures(g[5], 0)}.",
                   f"{g[4]} परखी गई स्ट्रैटेजी में {_END_WORDS[g[1]][1]} {g[2]} {g[0]} का है: {_figures(g[5], 1)}।")),
    (r"(Best|Worst) strategy of (\d{4}): ([^\n]+?), (\S+%) after costs, of the (\d+) backtested over that whole year\.",
     lambda g, _: (f"{g[1]} ki {_END_WORDS[g[0].lower()][0].replace('achha', 'achhi')} strategy: {g[2]}, kharche ke baad {g[3]}. Us poore saal {g[4]} strategies ka backtest hai.",
                   f"{g[1]} की {_END_WORDS[g[0].lower()][1].replace('अच्छा', 'अच्छी')} स्ट्रैटेजी: {g[2]}, ख़र्चे के बाद {g[3]}। उस पूरे साल का बैकटेस्ट {g[4]} स्ट्रैटेजी का है।")),
    (r"Nifty 50 made (\S+%) in (\d{4})\.",
     lambda g, _: (f"{g[1]} mein Nifty 50 ne {g[0]} diya.", f"{g[1]} में Nifty 50 ने {g[0]} दिया।")),
    (r"(\d)\. ([^\n]+?): ([+-][\d.]+%)(?=\n|$)", lambda g, _: (f"{g[0]}. {g[1]}: {g[2]}",) * 2),
    (r"This is a backtest, and one year is too short to choose a strategy by\.",
     lambda *_: ("Yeh backtest hai, aur sirf ek saal dekhkar strategy chunna theek nahi.",
                 "यह बैकटेस्ट है, और सिर्फ़ एक साल देखकर स्ट्रैटेजी चुनना ठीक नहीं।")),
    (r"Nifty made (\S+) a year over the same time\.",
     lambda g, _: (f"Usi samay mein Nifty ne saal ka {g[0]} diya.", f"उसी समय में Nifty ने साल का {g[0]} दिया।")),
    (r"(\d)\. ([^\n]+?): ((?:-?[\d.]+% a year|Sharpe)[^\n]+)",
     lambda g, _: (f"{g[0]}. {g[1]}: {_figures(g[2], 0)}", f"{g[0]}. {g[1]}: {_figures(g[2], 1)}")),
    (r"The first one beats the luck bar, a Sharpe of (\S+)\.",
     lambda g, _: (f"Pehli wali luck bar (Sharpe {g[0]}) se upar hai.", f"पहली वाली luck bar (Sharpe {g[0]}) से ऊपर है।")),
    (r"The first one does not beat the luck bar, a Sharpe of (\S+), so its result could still be luck\.",
     lambda g, _: (f"Pehli wali luck bar (Sharpe {g[0]}) se neeche hai, isliye uska result sirf kismat bhi ho sakta hai.",
                   f"पहली वाली luck bar (Sharpe {g[0]}) से नीचे है, इसलिए उसका नतीजा सिर्फ़ किस्मत भी हो सकता है।")),
    (r"The Library page shows (\S+) for ([^\n]+), but that is at the official open or close\. At prices an order could get, its Sharpe is (\S+)\.",
     lambda g, _: (f"Library page par {g[1]} ka {g[0]} dikhta hai, par woh official open ya close ke price par hai. Asli milne wale price par uska Sharpe {g[2]} hai.",
                   f"Library पेज पर {g[1]} का {g[0]} दिखता है, पर वह official open या close के भाव पर है। असल में मिलने वाले भाव पर उसका Sharpe {g[2]} है।")),
    (r"(\d+) are left out: tested for under (\d+) years, stored at prices an order could not get, or once down by all their money\.",
     lambda g, _: (f"{g[0]} strategies isme nahi hain: {g[1]} saal se kam test, aise price jo order ko nahi milte, ya kabhi poora paisa dooba.",
                   f"{g[0]} स्ट्रैटेजी इसमें नहीं हैं: {g[1]} साल से कम का टेस्ट, ऐसे भाव जो ऑर्डर को नहीं मिलते, या कभी पूरा पैसा डूबा।")),
    (r"([A-Z0-9&-]+) · ([^\n]+)", lambda g, _: (f"{g[1]} ({g[0]})",) * 2),
    (r"(Now|Last price) ([\d,.]+)(?: \((\S+) on ([\d,.]+)\))? · ([^\n]+)",
     lambda g, _: (f"{'Abhi' if g[0] == 'Now' else 'Aakhri price'} {g[1]}{f', pichhle close {g[3]} se {g[2]}' if g[2] else ''} ({g[4]})",
                   f"{'अभी' if g[0] == 'Now' else 'आख़िरी भाव'} {g[1]}{f', पिछले क्लोज़ {g[3]} से {g[2]}' if g[2] else ''} ({g[4]})")),
    (r"Last settled close ([\d,.]+) on (\S+)", lambda g, _: (f"Pichhla pakka close {g[0]}, {g[1]} ko", f"पिछला पक्का क्लोज़ {g[0]}, {g[1]} को")),
    (r"(\d+) sessions: ([+-]\S+%)", lambda g, _: (f"Pichhle {g[0]} trading din mein {g[1]}", f"पिछले {g[0]} ट्रेडिंग दिनों में {g[1]}")),
    (r"(\d+) sessions: low ([\d,.]+), high ([\d,.]+) \([^)]*\)",
     lambda g, _: (f"Pichhle {g[0]} trading din mein sabse neeche {g[1]}, sabse upar {g[2]} (split ka hisaab nahi)",
                   f"पिछले {g[0]} ट्रेडिंग दिनों में सबसे नीचे {g[1]}, सबसे ऊपर {g[2]} (split का हिसाब नहीं)")),
    (r"(?:One dataset is|(\d+) datasets are) behind:", lambda g, _: (f"{g[0] or 1} data late hain:", f"{g[0] or 1} डेटा पीछे हैं:")),
    (r"- ([^\n]+): (behind|stale|missing), last ([\w-]+)", lambda g, _: (f"- {g[0]}: aakhri {g[2] if g[2] != 'never' else 'kabhi nahi'}", f"- {g[0]}: आख़िरी {g[2] if g[2] != 'never' else 'कभी नहीं'}")),
    (r"and (\d+) more on the Data page", lambda g, _: (f"aur {g[0]} aur, Data page par", f"और {g[0]} और, Data पेज पर")),
    (r"(\d+) of (\d+) paper books hold (\d+) positions\. The Portfolio page lists them\.",
     lambda g, _: (f"{g[1]} mein se {g[0]} paper books mein {g[2]} positions khuli hain. Portfolio page par poori list hai.",
                   f"{g[1]} में से {g[0]} पेपर बुक्स में {g[2]} पोज़िशन खुली हैं। Portfolio पेज पर पूरी सूची है।")),
    (r"Your own paper orders hold nothing open\.", lambda *_: ("Aapke apne paper orders mein kuch khula nahi hai.", "आपके अपने पेपर ऑर्डर में कुछ खुला नहीं है।")),
    (r"Best sectors: ([^\n]+?)\. Worst: ([^\n]+)\.", lambda g, _: (f"Sabse achhe sector: {g[0]}. Sabse kharab: {g[1]}.", f"सबसे अच्छे सेक्टर: {g[0]}। सबसे खराब: {g[1]}।")),
    (r"Nobody can know which stock will rise (\d+)% in a (day|week|month), and I will not guess one\.",
     lambda g, _: (f"Koi nahi jaan sakta ki kaunsa stock ek {_TIMES[g[1]][0]} mein {g[0]}% badhega, aur main andaza nahi lagaunga.",
                   f"कोई नहीं जान सकता कि कौन सा स्टॉक एक {_TIMES[g[1]][1]} में {g[0]}% बढ़ेगा, और मैं अंदाज़ा नहीं लगाऊँगा।")),
    (r"Over the last year an actively traded NSE stock did that (?:about 1 time in ([\d,]+)|never)\. The ones that can rise that fast can fall as fast\.",
     lambda g, _: ((f"Pichhle ek saal mein aisa {g[0]} mein se 1 baar hua" if g[0] else "Pichhle ek saal mein aisa kabhi nahi hua") + ". Jo itni tezi se badhte hain, utni hi tezi se gir bhi sakte hain.",
                   (f"पिछले एक साल में ऐसा {g[0]} में से 1 बार हुआ" if g[0] else "पिछले एक साल में ऐसा कभी नहीं हुआ") + "। जो इतनी तेज़ी से बढ़ते हैं, उतनी ही तेज़ी से गिर भी सकते हैं।")),
    (r"What we do have is today's tested lists, not promises:", lambda *_: ("Hamare paas aaj ki test ki hui lists hain, yeh vaada nahi hai:", "हमारे पास आज की परखी हुई सूचियाँ हैं, ये वादा नहीं हैं:")),
    (r"Lists of (\S+)\. Each number is the stock's rating out of 100\.", lambda g, _: (f"{g[0]} ki lists. Har number stock ki rating hai, 100 mein se.", f"{g[0]} की सूचियाँ। हर अंक स्टॉक की रेटिंग है, 100 में से।")),
    (r"(Long term|Swing), ([^:\n]+): ([^\n]+)\.", lambda g, _: (f"{'Lambe samay' if g[0] == 'Long term' else 'Swing'}, {g[1]}: {g[2]}.", f"{'लंबे समय' if g[0] == 'Long term' else 'स्विंग'}, {g[1]}: {g[2]}।")),
    (r"No data here proves why, so I will not claim a cause\. What moved:",
     lambda *_: ("Asli wajah hamare data se sabit nahi hoti, isliye main wajah nahi bataunga. Kya hua:", "असली वजह हमारे डेटा से साबित नहीं होती, इसलिए मैं वजह नहीं बताऊँगा। क्या हुआ:")),
    (rf"What headlines of {_DATE} say \(their words, not checked\):",
     lambda g, _: (f"{g[0]} ki khabrein kya kehti hain (unke shabd, humne jaanche nahi):", f"{g[0]} की ख़बरें क्या कहती हैं (उनके शब्द, हमने जाँचे नहीं):")),
    (r"- ([^\n]+ \([^()\n]+\))(?=\n|$)", lambda g, _: (f"- {g[0]}",) * 2),
    (r"No daily prices are held for (\S+)\.", lambda g, _: (f"{g[0]} ke daily price yahan nahi hain.", f"{g[0]} के रोज़ के भाव यहाँ नहीं हैं।")),
    (r"No dataset is behind\. Everything is up to date\.", lambda *_: ("Koi data late nahi hai. Sab up to date hai.", "कोई डेटा पीछे नहीं है। सब अप टू डेट है।")),
    (r"Nothing is failing: no agent is in trouble, late or stuck\.", lambda *_: ("Sab theek hai: koi agent atka ya late nahi hai.", "सब ठीक है: कोई एजेंट अटका या लेट नहीं है।")),
    (r"Nothing is waiting for you\.", lambda *_: ("Aapke liye kuch baaki nahi hai.", "आपके लिए कुछ बाकी नहीं है।")),
    (r"Hello\. What would you like to know\? [^\n]+",
     lambda *_: ("Namaste. Kya jaanna hai? Jaise: Nifty kitna hai, meri paper books kaisi chal rahi hain, ya sabse achhi strategy kaunsi hai.",
                 "नमस्ते। क्या जानना है? जैसे: Nifty कितना है, मेरी पेपर बुक्स कैसी चल रही हैं, या सबसे अच्छी स्ट्रैटेजी कौन सी है।")),
    (r"I did not catch that\. Please say it again, or type it\.",
     lambda *_: ("Main theek se sun nahi paaya. Ek baar phir boliye, ya type kar dijiye.", "मैं ठीक से सुन नहीं पाया। एक बार फिर बोलिए, या टाइप कर दीजिए।")),
    (r'Your question stopped at "([^"\n]+)"\. Please say all of it\.',
     lambda g, _: (f'Aapka sawaal "{g[0]}" par ruk gaya. Poora sawaal phir se boliye.', f'आपका सवाल "{g[0]}" पर रुक गया। पूरा सवाल फिर से बोलिए।')),
)  # fmt: skip
_READ = tuple((re.compile(pattern), say) for pattern, say in _SENTENCES)


def say(answer: str, script: str) -> str:
    """One of our own fixed answers in Hindi or Hinglish; "" when any part of it has no fixed
    form here. Half a translation would hide what is missing."""
    if script not in (HI, HINGLISH):
        return answer
    said, rest = "", answer.strip()
    while rest:
        for pattern, made in _READ:
            if found := pattern.match(rest):
                after = rest[found.end() :]
                rest = after.lstrip()
                said += made(found.groups(), script)[script == HI]
                said += "\n" if "\n" in after[: len(after) - len(rest)] else " "
                break
        else:
            return ""
    said = said.strip()
    if script == HI:
        for table in (_DAYS, _MONTHS):
            for name, hindi in table.items():
                said = re.sub(rf"\b{name}\b", hindi, said)
    return said


_CANNOT = {
    HI: "अभी मैं इसका जवाब नहीं दे पा रहा हूँ, क्योंकि {why}। {later}",
    HINGLISH: "Abhi main iska jawab nahi de pa raha hoon, kyunki {why}. {later}",
}
_REASONS: tuple[tuple[str, str, str], ...] = (
    (r"kept for your own|used up|in 24 hours|requests? (?:a|per) day|today's", "aaj ki free AI limit khatam ho gayi hai", "आज की मुफ़्त AI सीमा ख़त्म हो गई है"),
    (r"did not find it", "yeh jaankari hamare data mein nahi mili", "यह जानकारी हमारे डेटा में नहीं मिली"),
    (r"figures? (?:my|its) records", "mere jawab ka ek number records se match nahi hua", "मेरे जवाब का एक आँकड़ा रिकॉर्ड से मेल नहीं खाया"),
    (r"halted|stopped|switched off", "agents abhi rok diye gaye hain", "एजेंट अभी रोक दिए गए हैं"),
)  # fmt: skip
_LATER = (
    "Market ka time, chhutti, index, kisi stock ka price aur aapke paper books main bina AI ke bhi bata sakta hoon.",
    "बाज़ार का समय, छुट्टी, इंडेक्स, किसी शेयर का भाव और आपकी पेपर बुक्स मैं बिना AI के भी बता सकता हूँ।",
)


def cannot(why: str, script: str) -> str:
    """The reply when nobody could answer, in Hindi or Hinglish, with the reason."""
    reason = next(
        ((a, b) for p, a, b in _REASONS if re.search(p, why, re.IGNORECASE)),
        ("AI model ne abhi jawab nahi diya", "AI मॉडल ने अभी जवाब नहीं दिया"),
    )
    pick = script == HI
    return _CANNOT[script].format(why=reason[pick], later=_LATER[pick])


_LEAD = {
    HI: "AI मॉडल अभी जवाब नहीं दे पा रहा, इसलिए हमारे डेटा से सीधे (अंग्रेज़ी में):",
    HINGLISH: "AI model abhi jawab nahi de pa raha, isliye seedha hamare data se (English mein):",
}


def lead(answer: str, script: str) -> str:
    """Our own English answer, for when no model could word it in their language."""
    return f"{_LEAD[script]}\n{answer}" if answer and script in _LEAD else answer
