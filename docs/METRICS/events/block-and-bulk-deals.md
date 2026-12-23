# Block and bulk deals; insider (SAST) disclosures; pledges

*Family: Market events and calendar. Id: `block-and-bulk-deals`.*

**In one line:** Large trades by named parties, and promoters' buying, selling or pledging.

**Where you see it:** Deals & filings tab.

**How we compute it:** NSE publishes bulk deals (more than 0.5% of a company's listed shares bought or sold in a day, in one or more normal-market trades) and block deals (single trades of at least Rs 25 crore in a separate window: 08:45 to 09:00 and 14:05 to 14:20, within 3% of the reference price, for delivery only). SAST and insider filings report promoter and insider changes; pledge data shows shares pledged by promoters.

**Data and freshness:** NSE evening reports (`make nse-reports`).

**Do we hold it:** Yes (ADR-095, ADR-096).

**What is normal (our data, as of 2026-10-30):** n/a

**How to read it:**

- A promoter buying in the open market is a stronger signal than a fund rotating a position.
- Rising pledges can force selling if the price falls.
- NSE charges a margin of at least 75% on stocks it lists for high promoter and non-promoter encumbrance (pledges and similar claims), F&O included. It says a listing is not an adverse action against the company.

**What it does not tell you:** Why a party traded.

**Traps:**

- SEBI raised the block deal minimum to Rs 25 crore in a circular of 8 October 2025; an older block deal could be smaller.
- NSE's circulars do not state the encumbrance level that puts a stock on the 75% margin list. We do not hold that list.

**Related:**

- [supply-ipos-ofs-qip](../events/supply-ipos-ofs-qip.md)
- [delivery-percent](../market/delivery-percent.md)

**Sources:**

- ADR-095, ADR-096; research 130; research 243 (SEBI and NSE documents, read 2026-12-23).

## Example answers

**Q:** A fund sold 2% of a midcap in a block deal.

**A:** A large holder exited in one trade; it removes an overhang if the buyer is a long-term holder, or signals concern if the seller was a long-term holder.
