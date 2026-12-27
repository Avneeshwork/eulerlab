# Fair-value estimate

*Family: Company fundamentals. Id: `fair-value-estimate`.*

**In one line:** What a share may be worth, from a model for its industry, similar companies and its own past prices.

**Where you see it:** Company page, and the chat.

**How we compute it:** Three estimates with equal weight; the industry model differs for lenders, growth, industrial, cyclical and regulated companies (`docs/ARCHITECTURE.md`, Fair-value estimates; research 315).

**Data and freshness:** Yearly results, month-end prices and the India 10-year yield. Rebuilt weekly.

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

- Research 315, ADR-292.

## Example answers

**Q:** Fair value 20% above the price?

**A:** The share costs less than our estimate. That did not predict a rise in past years, so check the range and why the three estimates differ.
