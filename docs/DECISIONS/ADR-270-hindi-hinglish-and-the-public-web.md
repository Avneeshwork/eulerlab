# ADR-270: Hindi and Hinglish, typed or spoken, and the public web when our data has nothing

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** the operator: "AI model is not understanding hindi, hinglish make it compatible and also its answer is not upto mark". True on both counts. The microphone listened for English only, so Hindi speech arrived as wrong English words. Answers written in code matched English words only. The prompt said nothing about Hindi script. And of the 13 questions really asked on 25 December, eight got a wrong, missing, partial or evasive answer.
- **Options:** (a) tell the model to handle Hindi and leave the rest; (b) translate every question with a model first; (c) read the everyday Hindi words in code, and let the model read the rest itself.
- **Choice:** (c). `assistant/hindi.py` finds the language, puts everyday words into English for the ready answers, and says those answers in Hindi or Hinglish.
- **Why:** a translation request would double what each question costs of a free allowance of 100 a day. The market's hours, prices, books and best strategy need no model in English, and now need none in Hindi.
- **Cost if wrong:** a missed word sends the question to the model, as before. A half-understood one is not answered from code: ADR-267's rule that every word must be known still holds.

**The answer is in the language of the question.** Devanagari gets Devanagari, Hinglish gets Hinglish. A follow-up that is only a name or a year keeps the language of the talk. The last line of the model's instructions says so, because among the other rules it was not followed. An answer of ours with no fixed Hindi form goes to the model to be worded. With no model left, it is given in English under a line in their language.

**Speech.** A browser hears one language at a time. A small button beside each microphone switches between English and Hindi (`hi-IN`), and the choice is kept. An answer in Hindi script is read by a Hindi voice on the computer, never by a web service. A question now ends after a pause of 1.8 seconds. It used to end at the first breath, which is how "I want to get a stock that" was asked.

**What the 13 real questions changed.**

- A noise ("Uh") and a sentence cut short are asked for again. They went to the model, which answered the question before them once more.
- A company's name is matched by its initials, words, spelling and then sound. "Metata motor" is Tata Motors, "SBI" is State Bank of India, and रिलायंस is Reliance. When two companies fit, both are given.
- "A stock that will rise 30% in a week" is told that nobody can know. It then gets how often that happened in the last year and today's tested lists. It was only refused.
- The best strategy comes with its yearly return first and what Sharpe means. The others get one short line each.
- The best or worst strategy of one year is ranked from the stored months by code. The free model gave the best of 2024 with the return of its whole test (34.63%) instead of that year's best (79.56%), and did so again after a note in the lookup. Only strategies tested in all twelve months count.

**The public web, when our data has nothing.** The operator, the same evening: "ensure gemini can collect information and answer better if no direct answer available". Google's own search is not on the free tier and this key is refused it (research 303). So `assistant/web.py` is a lookup of ours that any model can call: Google News headlines of 30 days with publisher and date, and the opening of two Wikipedia articles. A reply that still says only "not held" is asked once more, with the instruction to look outside. Only the words of the search leave the computer, and code first takes out keys, amounts, long numbers, addresses and our own rule names, whichever model asked (`fit_to_leave`). The answer says whose words they are. Nothing is stored, and no backtest can read it. Which model answers first is `chat.ask_any`'s choice, not this record's.

**The number check reads Hindi too.** It knows Hindi month names, words for a loss, and lakh and crore. Without them it would have thrown right Hindi answers away as made up.

**What the panel is asked is kept** in `data/agents/panel_talk.jsonl`, on this computer only, as the desks' talk already was. An answer given without a model left nothing to learn from.
