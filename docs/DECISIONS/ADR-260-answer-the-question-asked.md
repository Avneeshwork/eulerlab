# ADR-260: answer the question that was asked

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** the operator asked Tara "is market closed today" and was read the notes on the trend and on VIX: "i asked something else is telling me something else why? make agents to answer what is asked". Three faults. The model was not told the date and had no tool for NSE's calendar, so it searched the documents four times and was still going after 80 seconds, when a restart of the API cut it off. The page then showed any of its sentences that shared one word with the question. An office desk with no model gave a report on its own work whatever was asked.
- **Options:** a better model; a calendar tool for the model; our own data first, and an honest "I can't" last.
- **Choice:** the last. `assistant/everyday.py` answers the date, market hours and holidays with no model. For index levels, a price, the paper books, late data, the agents and a term's meaning, it gives the model what is held, or answers when there is no model. The page's sentence needs two of the question's words and most of them. Otherwise the reply says it cannot answer and why. A desk on fixed rules uses the assistant's model for chats. The panel's limit is 4 requests, not 6.
- **Why:** a fact we hold should not depend on a free allowance. The first two requests fit Groq's minute; each one after waited 16 to 31 seconds (operator's Mac, 2026-12-25).
- **Cost if wrong:** a question that is phrased in a new way misses the rules and goes to the model as before. A rule that is too wide would answer the wrong question, so `tests/test_everyday.py` holds a list of near misses that must get nothing. NSE's list covers one year; in a year with no list the answer says it cannot rule out a holiday.

**Changes ADR-245 and ADR-251.** Both let a desk or page give its own words when no model answered, whatever the question was.

**The same day, after 14 questions on the operator's Mac with the live model.** Four answers were wrong and three took over 20 seconds to repeat a figure they had been handed. The model invented a luck bar of 0, said no list of picks was held, and named weak breadth as the cause of a fall. So a plain question our data answers whole now gets that at once (`everyday.direct`); the luck bar, stocks on more than one list and "why did the market fall" were added; a cause is never stated, only what moved and what headlines said; and a common trading term may be explained from general knowledge, without figures. Questions that want thought (why, should, compare) still go to the model.

**Third pass, the same day.** All four failures were right on a second run on the Mac. What it still got wrong is fixed: a headline is quoted only when its date, direction and figures fit the session (publishers put new dates on old stories); a price on a closed day is the "last price", not "now"; a term comes with how to read it; and a question about improving a strategy must start from what was tried here, and say that a change is one more trial.

"My worst strategy" was named by the model from an archived one, and by a paper book the time before. The best and worst strategies and books are now worked out by code, as the Library page counts them, and handed to it.

Given the right strategy, the model still advised changes "proven" by cards that had failed. So how to improve the worst or best strategy is answered by code: its Sharpe, its gap to the luck bar, the closest ideas tried, and that a change is another trial. `claim_record` now gives each card's Sharpe at fills an order could get beside the first screen's flattering one, for every agent that uses it.

Where only some of a card's trades have minute bars, the answer and `claim_record` say how many. Cards are read again only when a file changes, so the answer takes 0.2 s, not 4.

"Highest annual return" was answered "not held". The Library page works the yearly return out as it is shown, and none of the model's lookups had it; the last-round instruction then told the model to say those two words. `assistant/library.py` now ranks the page's own strategies on annual return, fall, win rate, trades or Sharpe, with no model, and `strategy_results` gives the model the same list. A return is ranked only after costs, on three years or more, at prices an order could get; a higher one that is left out is named with the reason. A reply that says only "not held" is never shown.

No stored figure says how a strategy does in a falling or rising market, so that is said, with the smallest falls beside it; the model had picked a strategy for the word "short" in its title.
