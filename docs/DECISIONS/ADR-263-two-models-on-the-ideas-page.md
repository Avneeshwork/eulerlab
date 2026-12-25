# ADR-263: two models on the Ideas page

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** the Ideas page ran 22 models and a research agent's list. The operator asked to keep the two that have been good every year, one long-term and one swing, with a rating and its basis for each stock, an "i" button, an assistant, and an easy way to swap a model later.
- **Options:** (A) Stocks on the Move with promoter buying (H-0162); (B) Stocks on the Move with the old swing blend; (C) keep all and only redraw the page.
- **Choice:** A, by the operator. `config/screener.yaml` names the two; swapping one is an edit there and `make screener`. The other 20 models and the agent's list leave the page, the nightly build and the brief. Their code, results and paper books stay.
- **Why:** stored results only, nothing re-run. Stocks on the Move was up in 9 of 11 years (2016 to 2026, worst fall -29%) and ahead of the Nifty ETF in 6. H-0162 was up in all 4 of its years (July 2021 to November 2024, worst fall -12%). The old swing blend fell 41%. No model was up every year over a long test.
- **Cost if wrong:** both were picked after their results were seen, so expect less. H-0162 has a short, mostly rising history. The rating restates what each model ranks by; nobody has tested whether a higher one earns more, and the page says so. To undo this, revert the commit.

**Changes ADR-136, ADR-137 and ADR-138** (which lists the page shows and how the swing list was chosen) **and ADR-222** (the agent's list on the page).
