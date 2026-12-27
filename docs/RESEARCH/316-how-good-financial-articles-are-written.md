# 316 — How is a good financial article written, and what makes one read like a bot?

**Date:** 2026-12-27 · **Confidence:** medium. Pages were read through a summariser. Length and layout come from two published explainers, not a survey.

## Question

The operator, 2026-12-27: the content agent's article was "very bad": poor structure and flow, too short, no "important reference and conclusion". Later: it "should be in human written way not like a bot". What should the agent aim for, and what can code check?

## Sources

| Source | URL | Fetched | Used for |
|---|---|---|---|
| CFA Institute, Enterprising Investor contributor guidelines | https://rpc.cfainstitute.org/blogs/enterprising-investor/enterprising-investor-contributor-guidelines | 2026-12-27 | Main point first, sources, plain style |
| CFA Institute, contributor FAQs | https://rpc.cfainstitute.org/blogs/enterprising-investor/contributor-faqs | 2026-12-27 | Length |
| Schwab, What is implied volatility | https://www.schwab.com/learn/story/what-is-implied-volatility-basics-examples | 2026-12-27 | Layout of a long explainer |
| Ally, Options trading for beginners | https://www.ally.com/stories/invest/what-is-implied-volatility | 2026-12-27 | Layout of a long explainer |
| NPR Training, nut graf and lead | https://www.npr.org/sections/npr-training/2025/05/29/g-s1-64764/nut-graf-and-lead-duos-that-point-readers-in-the-right-direction | 2026-12-27 | The opening |
| Paul Bradshaw, explainer recipe | https://github.com/paulbradshaw/journalismrecipebook/blob/main/explainer.md | 2026-12-27 | Order of sections |
| IJNet, understandable business stories | https://ijnet.org/ru/node/19620 | 2026-12-27 | Few figures, terms explained |
| Beutler Ink on Wikipedia's "Signs of AI writing" | https://www.beutlerink.com/blog/how-to-spot-ai-writing | 2026-12-27 | Marks of a chatbot |
| TechSpot on the same guide | https://www.techspot.com/news/109186-subtle-signs-give-away-chatbot-writing-according-wikipedia.html | 2026-12-27 | Marks of a chatbot |

## Findings

1. **Length.** CFA Institute asks for 800 to 1,000 words (600 to 1,200 in its FAQ). The two explainers run to about 1,900 to 2,300. Ours had about 450.
2. **Layout.** Both explainers open with key takeaways, then a plain definition, how it works, and worked examples in made-up numbers. Schwab ends with a bottom line.
3. **Opening.** The point and why the reader should care come by the second to fifth paragraph (NPR).
4. **Sources.** "All facts must be backed up by reliable sources", linked where the fact is used (CFA Institute).
5. **What sounds like a bot.** Stock words (delve, pivotal, landscape), "it's not X, it's Y", lists of three, em dashes, heavy bold, "moreover", tidy summing-up, and invented references.

## Decision

An article has a dated headline, a line under it, 3 or 4 takeaways, 4 to 6 sections with one worked example and one table, "The bottom line", and a numbered reference list. It aims at 1,100 to 2,100 words. The model writes in parts and edits the whole. Code measures the layout, repeated sentences, stock phrases, runs of definitions and even sentence lengths (`content_article.faults`), and writes the reference list itself (ADR-289).

## Not found

- Nielsen Norman Group's page on how people read online could not be opened (the fetch service's limit), nor Morningstar's editorial policy. Nothing here rests on them.
- Wikipedia's own page was not opened; two articles about it were.
- No test shows that text free of these marks is judged human. The operator's reading is the test.
