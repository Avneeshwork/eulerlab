# ADR-292: Fair value by industry, checked against similar companies and own history

- **Context:** One book-value model for every company put the typical one 80% below its price. The operator asked for realistic models that differ by industry and make sense beside the real world (2026-12-27).
- **Options:** (a) tune the one model; (b) one cash-flow style model for each kind of business, alone; (c) (b), blended equally with a price from similar companies and one from the company's own past multiples.
- **Choice:** (c), picked by the operator. Six groups: lenders, steady growth, industrial, cyclical, regulated, and limited (insurers, property, holding companies, brokers and fund managers, conglomerates), which get the two market checks only and say why. The page shows all three, the blend, the lowest and the highest.
- **Why:** platforms choose the model by type of company, and multiples fit prices best inside an industry (research 315). A textbook model alone put the market at about half its price in every year from 2017, so each industry's result is divided by its usual gap over the past five years. The page shows the textbook figure too.
- **Rebuilt every two weeks** (operator, 2026-12-27) from the nightly run, not by a new timer, so nothing has to be installed and a failed night is tried again. A build that lost half its companies is not kept.
- **Cost if wrong:** a misleading number on a page and in the chat. No strategy, order or gate reads it. It does not predict returns, and the page and the chat say so. Replaces the single model of research 119.
