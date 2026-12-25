# 296 — Can the workbench hear and speak without sending the sound away?

**Date:** 2026-12-25 · **Confidence:** high for Chrome's interface, medium for Safari, low for how well it hears Indian company names (not tried with a real voice).

## Question

The operator wants to speak to the desks and hear the answers. Which part of that stays on the Mac? Also: where do the Indian headlines and the broker logos come from?

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| MDN, SpeechRecognition | https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition | 2026-12-25 | Secondary, official browser docs |
| Chromium 159 (`available()` called for four languages and four qualities) | (measured) | 2026-12-25 | Measured |
| Google News India feed, from the operator's Mac: HTTP 200, 100 stories, 1.26 s | https://news.google.com/rss | 2026-12-25 | Measured |
| FYERS, Angel One icons | https://fyers.in/icon.png, https://www.angelone.in/favicon.ico | 2026-12-25 | Primary |
| Dhan icon: the picture of its GitHub organisation, `dhan-oss` | https://github.com/dhan-oss | 2026-12-25 | Primary |
| Zerodha icon: simple-icons, same mark as Zerodha's GitHub picture | https://github.com/simple-icons/simple-icons | 2026-12-25 | Secondary |

## Findings

1. **By default the browser may send the sound to a server.** Chrome 139 added `processLocally`, with `available()` and `install()` to fetch a language pack once. Safari has no such setting.
2. **Asking for a better quality loses the local pack.** Chromium 159 answers "downloadable" for English (India), English (US) and Hindi, but "unavailable" to all of them when `quality` is `dictation` or `conversation`. So the page asks for no quality.
3. `available()` can go on saying "downloadable" until `install()` is called, though the pack is there. The page remembers the choice and calls `install()` again.
4. A reading voice says whether it is on the computer (`localService`). Only those are used.
5. Google's stories are not in time order, and each title ends with its publisher. `live/headlines.py` handles both.
6. A search for DII also finds a Canadian share whose ticker is DII; it topped the list on the operator's Mac. The search is now narrower, and a title naming a share listed abroad, as in "(DII.A:CA)", is dropped.
7. Google also lists brokers' price pages and "trading window closed" notices as stories. The first Companies search returned nothing else. Six others were tried on the Mac. The one kept asks for shares that jump, surge, fall or slump on pages that name NSE or BSE: of its newest 15 stories, 12 were about Indian companies and one was foreign. The pages are dropped by their titles, as are token prices in rupees and cricket auctions.
8. Company stories come out in market hours, so on a holiday the newest sixty stories hold almost none. Each topic keeps its own newest fifteen.
9. Some publishers put a new date on an old story. That is not caught.

## Decision

ADR-258.

## Could not find

- How long Google or Apple keep the sound of a question.
- Whether Google limits how often the news feed may be asked. The page asks five questions every five minutes, and only while it is open.
- Real words from a real voice: this machine has no microphone. The path was tested with a stand-in, and the language pack could not be downloaded here (T-4907).
