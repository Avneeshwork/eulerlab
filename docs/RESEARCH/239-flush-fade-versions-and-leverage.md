# 239 — Three new flush-fade versions on six unseen coins, and leverage

**Date:** 2026-12-22 · **Confidence:** high that none passes its bar; medium that the bounce after a crash is real; low on its size

**Result first: all three versions fail their pre-registered bar, two of them narrowly.** All three make money on average after Delta's normal fees, which H-0376 did not. Fading only moves of 3% or more made +48.1 bps a trade (647 trades), with a t of daily means of 2.33 against the 2.4 needed. A few crash days carry much of it. Looking inside the results, nearly all the profit comes from buying crashes; shorting spikes loses. That was seen after the fact and needs its own test.

## Question

Operator, 2026-12-22: "we can take leverage also and test and work more on this concept", after H-0376 failed (research 238). Plan approved with "go": three versions, judged once on six coins the rule had not seen, leverage only on a version that pays at normal fees, and stop if all three fail.

## Sources (fetched 2026-12-22)

- Prices: Binance USDT-M futures 1-minute files. Open interest: Binance 5-minute `metrics` files. Both from https://data.binance.vision/data/futures/um/. Spot checks found no metrics file on 2021-10-01 and one on 2021-12-15, so the window starts there.
- arXiv:2608.03616, https://arxiv.org/html/2608.03616, read in part through a summariser: open interest falls about 25-70% in large cascades. It gives no trading result.
- Lim, B. C., *Anatomy of a Crypto Cascade*, https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6579278, abstract only: the crash of 2025-10-10, minute by minute.
- Fees and the Scalper Offer: research 238 (A-187, A-188).

**Not found:** any study with a net trading result for buying after a liquidation cascade.

## Leverage on the old rule

H-0376's 1,804 trades from 2021 to 2025, the full balance behind each trade, liquidation not modelled. Rs 100 becomes:

| Leverage | Scalper Offer | Normal fees | Worst fall, offer |
|---|---|---|---|
| 0.5x | 104 | 61 | −49% |
| 1x | 88 | 30 | −75% |
| 2x | 31 | 4 | −96% |
| 3x | 3 | 0.1 | −100% |

Leverage multiplies fees and losses along with the edge. It cannot make a thin edge pay.

## Method

Cards H-0380 to H-0382 were committed before any price of the six coins was downloaded. The 2% and 3% thresholds were set from signal counts on ETH, SOL, BNB and XRP, not returns. `strategies/studies/crypto_flush_versions.py`, `make crypto-flush-versions DIR=…`. DOGE, LINK, LTC, ADA, AVAX and TRX, 2021-12-15 to 2026-12-14, one run. A second run was byte-identical.

## Findings

| | F1 forced selling only (H-0380) | F2 bigger flushes (H-0381) | F3 limit entry (H-0382) |
|---|---|---|---|
| Trades | 444 | 647 | 3,275 |
| Win rate, normal fees | 57% | 60% | 54% |
| Gross bps | +43.3 | +62.1 | +13.9 |
| With Scalper Offer | +35.2 | +54.0 | +10.3 |
| **Normal fees (decides)** | **+29.3** | **+48.1** | **+4.4** |
| 2x normal costs | +15.3 | +34.0 | −5.1 |
| Halves | +14.6 / +83.2 | +35.0 / +67.6 | +5.2 / +3.2 |
| Years positive | 3 of 5 | 5 of 5 | 3 of 5 |
| t of daily means (needs 2.4) | 1.72 | 2.33 | 3.19 |
| Random entries, gross | −2.8 | +1.2 | +0.8 |
| Verdict | FAIL on t | FAIL on t | FAIL at 2x costs |

### Leverage on the three versions

Isolated margin, one sixth of the balance behind each trade, normal fees, liquidation walked minute by minute (A-191). Rs 100 becomes (worst fall):

| | F1 | F2 | F3 |
|---|---|---|---|
| 1x | 123 (−5%) | 164 (−16%) | 123 (−26%) |
| 2x | 148 (−9%) | 257 (−29%) | 143 (−46%) |
| 3x | 174 (−14%) | 385 (−41%) | 158 (−62%) |
| 5x | 233 (−22%) | 117 (−81%), 4 liquidated | 24 (−92%), 4 liquidated |
| 10x | 398 (−40%) | 49 (−98%), 15 liquidated | 1 (−100%), 24 liquidated |

F2 peaks near 3x among the levels tried and then collapses. F1's figures look safe only because it has 444 trades and no liquidation in this sample.

### What carries it (looked at after the run, descriptive only)

- **A few days.** Without its three best days F2 falls from +48.1 to +15.6 bps, F1 from +29.3 to +6.6, F3 from +4.4 to −1.4. 2025-10-10 is a top day in all three. Fills that day are doubtful: AVAX's best trade enters at 11.40 and exits 14 minutes later at 19.40.
- **Timing.** Filled one minute later, F2's t drops from 2.33 to 0.91. F1 filled with no delay has t 3.3 instead of 1.72, so the open-interest filter depends on how fast that number arrives.
- **Direction.** Net bps at normal fees:

| | Buy a crash | Short a spike |
|---|---|---|
| F1 | +44.4 | −35.6 |
| F2 | +112.2 (373 trades) | −39.3 |
| F3 | +23.0 | −18.2 |
| Old four coins, 3%+ moves, 2021-10 to 2026-12 | +57.9 (226 trades, t 3.5) | −28.2 |

The old four coins show the same split, and there the crash side holds without 2025-10-10 (+80.2). This is not a second independent proof: coins crash on the same days, and the split was found by looking.

## Limits

- 1 bp slippage is likely too low in a crash. F2 has room for it on average; F3 does not.
- Binance prices stand in for Delta's. Whether Delta India could have filled these orders is unknown, and its spreads in a crash have not been measured.
- Six coins that survived to 2026. LTC and TRX miss five days each in 2022; open interest is missing for 9 of 3,765 signals.
- Indian crypto tax (A-006) is not included.

## Decision

All three cards are rejected and none is retuned. The approved plan says work on this idea stops here, so continuing is the operator's decision (T-4784). If it continues, the honest next step is one new card, "buy a 3%+ crash, never short", fixed before it runs on coins not used so far and then forward.

## Open questions

- Does the crash bounce hold on fresh coins and on new days?
- What are Delta India's real spread and depth in a crash?
- How quickly does Binance's live open interest update?
