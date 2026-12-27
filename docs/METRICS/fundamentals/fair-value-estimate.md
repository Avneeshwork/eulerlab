# Fair-value estimate

*Family: Company fundamentals. Id: `fair-value-estimate`.*

**In one line:** What a share may be worth, from a model for its industry, similar companies and its own past prices.

**Where you see it:** Company page, and the chat.

**How we compute it:** Three estimates with equal weight; the industry model differs for lenders, growth, industrial, cyclical and regulated companies (`docs/ARCHITECTURE.md`, Fair-value estimates; research 315).

**Data and freshness:** Yearly results, month-end prices and the India 10-year yield. The comparison with other companies is rebuilt every two weeks in the nightly run; the company's own price and results are read each time the page opens.

**What is normal (our data, as of 2026-12-15):** the typical company is 6% below its price; 38% are within 25% of it.

**How to read it:**

- A rough cross-check, not a target price. Read the range before the single figure.
- Compare the gap with the typical company, not with zero.

**What it does not tell you:** A recommendation.

**Traps:**

- It did not predict which shares rose in 2018 to 2025.
- Two of the three estimates use market prices, so it sits near the price partly by design.
- Large software companies come out high: past years held much higher prices for them.

**Related:**

- [company-pe](../fundamentals/company-pe.md)

**Sources:**

- Research 315 (every source and the full test tables), ADR-293.

## The model, step by step

We make up to three estimates of what one share is worth and blend them with equal weight. The blend is a geometric mean, so an estimate at half the price and one at twice the price cancel out.

**1. The model for its industry.** What the company's own profits or book value are worth to somebody who asks for a fair return. Each industry gets the equation that suits it:

| Kind of company | Industries | How it is valued |
|---|---|---|
| Lenders | Banks, lenders | Book value, plus the return earned above its cost for 15 years. 35% of that edge is kept for ever |
| Steady growth | Software, consumer goods, healthcare | Profits grow, then slow to 6% a year over 15 years, or 20 for a steady company with a high return |
| Industrial | Automobiles, capital goods, durables, consumer and business services, telecom, transport | The same, over 12 years |
| Cyclical | Metals, oil, cement, chemicals, paper, textiles, farm products, construction | The same, over 10 years, starting from half this year's profit and half a mid-cycle profit |
| Regulated | Power, infrastructure | Like lenders, with a lower limit on the return |
| Limited | Insurance, property, capital markets, holding companies, conglomerates | No model: what they are worth depends on figures we do not hold. Only estimates 2 and 3 are used |

**2. Similar companies.** What the market pays today for the same growth, return, steadiness, profit margin, payout, size and industry. It is fitted on every regularly traded NSE company, not only on a few hand-picked peers. It uses price to profit, price to book for lenders, utilities and property, or price to sales for a company with almost no profit.

**3. Its own history.** What the market has usually paid for this company's profit or book value, moved a little (0.7 to 1.2 times) if its growth or return has changed. It needs three years of prices.

## The return we ask for

Return asked = India's 10-year bond yield, less 1.87% for the risk of the government defaulting, plus beta times 6.92%.

- Beta is how much the share moves with the market: 35% the company's own over five years, 65% its industry's, kept between 0.7 and 1.5.
- 1.87% and 6.92% are Professor Damodaran's figures for India. The default risk is taken off because 6.92% already holds it.

## The usual gap

Textbook models put the whole Indian market at about half its price, in every year we tested. A page built on that alone would call nearly everything overpriced, which is what the old model did. So the industry model's result is divided by its industry's usual ratio to price over the past five Augusts. The (i) button on a company shows the result before and after this step.

## A worked example: TCS on 24 December 2026

- Profit a share 142.64, expected growth 10.0% a year and fading, return asked 12.1%.
- The textbook sum gives Rs 2,427. Software companies were usually at 35% of their price on that sum, so the industry model says Rs 6,914.
- Similar companies say Rs 2,765. Its own history says Rs 3,189.
- The blend is Rs 3,936, the range Rs 2,765 to Rs 6,914, and the share cost Rs 2,475. The highest is over twice the lowest, so confidence is low.
- This looks too high beside the analysts' Rs 2,443. The past five years hold much higher prices for software than today's.

## Range and confidence

- The range runs from the lowest estimate to the highest.
- Confidence is medium when all three estimates exist and the highest is under twice the lowest. Otherwise it is low. It is never high.

## How well it did

On 596 companies at 15 December 2026 prices, and on past years:

| Test | Old single model | This model |
|---|---|---|
| Typical value against price | 80% below | 6% below |
| Middle distance from 31 analyst targets | 81% | 27% |
| Link with the next year's returns, 2018 to 2025 (0 is chance, 1 is perfect) | 0.04 | 0.02 |

It gives believable values. It does not pick winners. Two estimates come from market prices and the third is scaled to them, so being near the price is partly by design. Analysts' targets are only compared with, never used.

## When it is rebuilt

- Every two weeks the nightly data run refits the comparison with other companies, the industries, betas and usual gaps, and values the 600 largest companies for the chat. If it fails, it tries again the next evening, and a page says so after three weeks.
- A rebuild that values less than half as many companies as the last one is thrown away, and the last one stays.
- By hand: `make fair-value-market`. `make fair-value-study` also repeats the tests above.
- The equations and fixed settings do not change by themselves. They live in `src/eulerlab/fair_value/models.py`.

## Example answers

**Q:** Fair value 20% above the price?

**A:** The share costs less than our estimate. That did not predict a rise in past years, so check the range and why the three estimates differ.
