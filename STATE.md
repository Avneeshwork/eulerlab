# STATE — where this project is right now

**Status:** COMPLETE — every code sprint in the build plan (0–28) plus the workbench. In flight: the move to a server (ADR-164, T-4548 to T-4556), Postgres for shared state (ADR-165 to ADR-167, T-4557 to T-4562, off by default), multi-user (#113: login and per-workspace records done; gate settings wait on a decision), the first step toward a multi-user platform (issues #111-#132); five microstructure rules (T-4285; strategy 5 waits on a FYERS token).
**Blocked:** the agents are not halted, but none has run on a schedule since 15 December: their jobs are off, Anthropic has no credit and the Mac's disk is 99% full (T-4868 to T-4870). Research 192 has the agent fund's first real-data numbers. Built 2026-11-14 (ADR-190): every model request kept in full (`make agent-replay`), and the autopilot researches with tools (screens on 2016-2023 only, each counted) before it writes; not yet run on real data (T-4617). Also built (ADR-191): agents define new signals as formulas that code checks for look-ahead and copies, measure IC and event studies before screening, and keep a research agenda across nights (`make agenda`). Weak signals can be combined into one walk-forward book (ADR-192, `make combine`), and every screened rule can be scored forward to measure the backtest haircut (ADR-193, `make forward-shadow`, not scheduled). HISTORY #91: the swing book would have dropped every swing after 2024-11-30 (no book affected yet); fixed. The engine can price fills with spread and impact (ADR-194, `make reprice`), off until calibrated. Screens price each fill once and run across cores (ADR-195). Agent evals keep every run and show the trend (ADR-197, `make agent-evals-trend`); the scout and engineer get their first baselines from `make agent-evals MODEL=1` (T-4595). Gap audit: issue #161.
**Next:** build and start the containers (`docker compose up -d`, T-4553), then the regulatory research for a subscription platform (#112) and the multi-user design (#113). Also: live-price paper from the first session after the jobs are loaded (T-4525), then the pilot decision (T-4528).

**2026-12-27:** a new strategy is backtested up to 3 months before the day it is first tested, and its forward test starts there (ADR-296). That day is written on its card and never moves. Strategies already judged keep their dates. The agents need `make agents-resume` once, because the constitution changed.

**2026-12-27:** every agent request opens as a document (ADR-295): the idea, results by year, weak points, the way to the Library and what Approve does, with Save as PDF. Your views and next step are kept and passed to the agent. No agent has acted on such a note yet (T-4964).

**2026-12-27:** the gate works again (ADR-294). Parallel tests on 24 December forked the trial ledger, so every validation refused to run. No row was changed. One writer at a time now. Six approved strategies wait for `make gate-retry` on the Mac (T-4962).

**2026-12-27:** a fair value model for each kind of company (ADR-293, research 315), checked against similar companies and own history. The typical company is 6% below its price, against 80% before. It does **not** predict returns, and large software companies look too high. The comparison rebuilds itself every two weeks in the nightly run and keeps the old one if the new one loses companies. Both (i) buttons on the panel link to a plain guide at `/handbook.html#fair-value-estimate`. On the Mac after updating: `make nse-reports`, then `make fair-value-market` (T-4958).

**2026-12-27:** articles that answer what you asked, with real references, a date and a conclusion, shown as a finished page (ADR-291, research 316). A video's length and style are picked before the script, and any draft can become a video.

**2026-12-27:** Haiku replaces Opus and Sonnet as the agents' everyday paid model; Sonnet 5.6 is asked once when Haiku fails, up to 50 a month (ADR-292, research 317). Free model order: Nemotron, Helium, Gemini-Lite, then Groq last. A paid answer is reused for the same question within 24 hours. The 3-answer cap that stopped the walk before the backup is fixed.

**2026-12-26:** agents that search everything and learn from corrections (ADR-283, research 312). Search now reads whole files, by words and by meaning, Hindi and Hinglish too: 43 of 45 test questions find their record, against 28. "Wrong?" under any answer saves what was right. Ten agents have a skill test, and each week may try one better way of working, kept only if it wins on hidden cases twice. NVIDIA's Nemotron 3.5 Super is asked first for research, strategy and coding work, and Gemini Helium before it for the hardest requests; NVIDIA may keep and train on what it is sent, and accounts stay blocked. Not yet run with a real model: `make agent-skills` on the Mac (T-4953). Kimi and MiniMax did not answer on the key (T-4954). Nemotron now also reads papers when Helium is used up, and all programs share one count of each free model's limits (ADR-284).

**2026-12-26, later:** spoken answers are worded like a person says them, in the language asked in, and the microphone hears English, Hindi or both without a switch (ADR-285, research 314). **2026-12-27:** all market data is open to every desk (ADR-288), and a hard typed question is looked up by a light model and thought through by the strongest free one (ADR-289).

**2026-12-25:** paper books that could not trade (ADR-271): 12 of the 14 deleted books lacked price history or never saw new disclosures. Both are fixed, a book with no trade is no longer promoted, and the page says so. No book was restarted (T-4952).

**2026-12-25:** Indian shares and ETFs from the Trade page with real money, at Dhan, Zerodha or Angel One (ADR-281, research 310), **switched off, tested only against pretend brokers**. Each broker first needs its fixed internet address, `make broker-check BROKER=...`, and one supervised share in market hours (T-4945, T-4942). Steps: `docs/RUNBOOKS/share-real-money.md`.

**2026-12-25:** Gemini, free, answers your typed and spoken questions first, and stands behind Groq for the agents (ADR-269). Google may keep and read what it is sent; trading accounts, live books, logins and keys are kept back in code, and those questions go to Groq.

**2026-12-25:** agents carry on with the second free model halfway through a job, and share Groq's tokens a day as well as its requests (ADR-268). Their timers on the Mac are still not loaded, so nothing runs by itself yet (T-4870).
**2026-12-25:** a live option chain to trade structures from (ADR-282, research 311): Trade ► Options, Live. Press prices to put legs together, see payoff, margin, break-evens and the most it can lose, and open it whole on paper. Real money through Dhan is built and **switched off**; no order has been sent. Proved on a pretend Dhan only: needs a market morning (T-4937) and `make dhan-options-check`.

**2026-12-25:** two models on the Ideas page (ADR-263): Stocks on the Move for the long term, promoter buying (H-0162) for swing. Each stock has a rating and the reasons; "About this model" shows every year against Nifty and the weak points; ask or compare beside the table. The other 20 models left the page, the nightly build and the brief, not the repository. On the Mac: run `make screener` once after updating (T-4915).

**2026-12-25:** AI that lasts the month (ADR-264): Gemini Helium, free, reads published papers for the research agent; Rs 200 of the Rs 1,000 is kept for the Haiku backup; Telegram says when credit runs out or 80% is spent; Opus and Sonnet get 240 seconds. No Claude credit yet, so the paid parts are tested offline only (T-4868).

**2026-12-25:** economy figures on release day (ADR-259): a half-hourly job, `make india-macro-due`, asks a source only when its number should be out and is not held, asks again the same day, and says on the Economy tab and once on Telegram when one is late. Tested on past release dates; no real release has landed under it yet (T-4906).

**2026-12-25:** agents answer the question asked (ADR-260): market hours, holidays, index levels, prices, your books and terms come from our own data, with or without a model, and a desk that cannot answer says so and why.

**2026-12-25:** a Today page you can act on (ADR-258): decisions, stuck books and stock ideas with their buttons, a chart that opens on today, Indian headlines, and answers in full where you asked. Ask any desk by voice and hear it answer; the page says when your voice would leave the Mac. Downloads can be stopped, and broker logins have their own page. Not yet tried with a real voice or in market hours (T-4907, T-4908).

**2026-12-25:** Shorts and long videos from the content agent's scripts, as flat drawings, a stickman trader, a professor's storybook, in 3D, or in 3D with your own character as host (ADR-257): Office ► Content, "Make a video". It plans the shots, you change them, say each line in your own voice (the Mac reads the rest as a guide), and save the video to Movies. Nothing is uploaded. Not yet tried with a real voice or a real model's directions (T-4903). **2026-12-27:** creator-style 3D upgraded toward institutional quality: ACES tone mapping, film grain, three-point lighting with face fill and hair rim, anticipation and follow-through in gestures, breathing cycle, micro-expressions (squint, brow asymmetry), SSS-like skin, enhanced eye reflections, floating motes in outdoor scenes, wind-driven hair sway, ambient room tone and cloth foley on cuts.

**2026-12-25:** security and resilience audit, five fixes (ADR-255): other web pages can no longer reach the local app; live trading survives lost files, a full disk and refused logins; model-written code is tested without the broker keys; orders, paper books and unpushed commits are backed up; libraries updated. Fake broker only. On the Mac: 7.8 GB free and no backup since 15 December, so `make health` is red until `make agents-backup` runs (T-4895).

**2026-12-25:** a new logo (ADR-254): the letter e, drawn from the unit circle and the curve e^x. One file, `web/app/icon.svg`, used by the top bar, login page and browser tab.

**2026-12-25:** Settings in place of the Data tab, paper books you can stop, archive and delete, live charts drawn at once from kept candles, one large Economy chart, new Performance and Risk cards (ADR-252).

**2026-12-24:** every screen redone like the office (ADR-251): six rooms, a host at a 2D desk on each page who reads you its numbers and takes questions, and things to press in place of filters. Pages show their main content in 0.2 to 1.2 s on a copy of the real data. Library figures and links corrected (`docs/HISTORY.md`). Groq: two free models, and a share kept for you (ADR-250). Three momentum paper books hold cash funds (T-4892).

**2026-12-24:** a marketing and content agent (ADR-248): one draft each weekday from the project's own records, on AI ► Content. You edit, approve and post; it cannot. Code refuses advice, performance figures, stock names and private things. All 17 agents were also run on a bare machine and seven faults fixed (`docs/HISTORY.md`).

**2026-12-24:** calmer and faster screens (ADR-247): every page opens in about a second on a copy of the real data (the strategy list alone took 7 to 84 s), one look in light, dark and phone, paper books on one line each. `make workbench` now serves built screens.

**2026-12-24:** the AI page opens on an office (ADR-243, ADR-245, ADR-246): one real 3D floor with every agent at its desk, live or replayed for a past day. Turn it, zoom, look from above or walk inside. Click anyone to ask a question, give an instruction, pause, set a rule for today, send work back or take it over; one button stops all staff. Built and pressed on a copy of the Mac's records; no agent has run on a schedule under it, and no real model has answered a chat yet (no keys here), only the account written by code.

**2026-12-24:** agents that turn up (ADR-242, `docs/RUNBOOKS/agents-back-on.md`): Claude requests now count against the Rs 1,000 cap (they were logged as 0 tokens); when Groq fails an agent asks Claude Haiku, then fixed rules; a task that found no model waits and runs again; a repeated alert is one row; `make agents-tidy` clears stuck tasks. Tested offline only; the backup needs credit.

**2026-12-25:** real crypto orders from the Trade page (ADR-265, research 299), **switched off; the whole path passed on Delta's demo account**: Paper, Demo and Real money side by side, a phrase to switch real money on for one day, a second press for each order that opens something, stops held by Delta, and `make delta-stop`. The second key is in and the demo test passed on the Mac, so the operator can switch it on (T-4921). The page also shows the balance, the bots' results, and what each safety control does. Open trades close in part or whole, now or at a price, and closed trades keep their result after charges (ADR-266).

**2026-12-25:** paper crypto with leverage (ADR-261, research 297): Delta's own choices for each coin, a ₹1,00,000 paper wallet, margin, funding, and liquidation by Delta's fair price, drawn on the chart. Stops and targets only when the operator sets them. Limits on loss, order size, position and orders a day are now settings on the page, none preset (ADR-262).

**2026-12-25:** strategies on the Trade page's charts (ADR-253): tick any that traded the symbol to see past and paper trades with their score there and the gate's verdict; 14 minute rules also signal live. NSE signals still need a run in market hours (T-4883).

**2026-12-24:** paper orders from the chart (ADR-249, research 294): buy, sell, stop and target by click and drag, a ticket with the best five bids and offers, and a list of positions. Fills come from live prices with real charges. No real order can be sent. NSE shares and options still need a run in market hours (T-4881).

**2026-12-24:** Trade page (ADR-244, research 291): several live charts to split, resize, tab, float or open in their own window, with a watchlist, saved layouts, 40 drawing tools and 13 indicators.

**2026-12-24:** live prices on the Charts page (ADR-241, research 290): Angel One for NSE, Delta Exchange for crypto, Dhan for options. Checked on the real Delta feed; Angel One and Dhan still need a run on the Mac in market hours (T-4862). No order can be sent from it.

**2026-12-24:** the ₹1,000 stock pilot's order path (ADR-238 to ADR-240): capped limit orders, every live order through the crash-safe order manager, a stop at the broker behind each position, the kill switch's limits connected, trading in its own process (`make live-trader`). Tested against a fake broker only (S-081); no real order sent. Next: a fixed IP address (T-4546), one supervised share (T-4852), then options on paper (T-4854).

**2026-12-22:** five event-day intraday stock rules (ADR-235, research 242, `make event-day-rules`): all FAIL at 1x, so none was run at 4x. Best t 0.95 (shorting new listings at the anchor unlock, +26 bps net a trade); shorting QIP launches lost 40 bps. The six paper-rated scalps at 4x grow faster and fall further (H-0146: worst fall 13% to 44%).

**2026-12-22:** five new minute-level ideas (ADR-231, research 238, H-0375 to H-0379): **all fail their pre-registered bar**. One lead: stocks that NSE's new closing auction prints 1% under its reference rebound by 09:20, +104 bps a trade after costs, but on 32 days and mostly three index-rebalance days (t 1.41). Next is a forward test, the operator's call (T-4781). Three new flush-fade versions on six unseen coins (ADR-232, research 239, `make crypto-flush-versions`) also fail their bar, but pay at normal fees; buying crashes only, on 20 more coins, makes +57 bps a trade but on too few days (t 0.50), so the flush idea is closed (T-4784). Six rules on Delta's low-fee gold, silver and US-stock contracts (ADR-233, research 240, `make low-fee-scalps`) fail too: the moves are real on metals but no bigger than the cost. The operator's own gold rule (ADR-234, research 241, `make gold-orb-gap`) fails as well: -2.3 bps a trade on 47 new trades, +0.3 on its own five years.

**2026-12-17:** BTC support/resistance (ADR-230, research 231 to 234): twenty-two pre-registered tests, `make crypto-sr`, `crypto-sr-swing`, `crypto-sr-quality`, `crypto-sr-features`, `crypto-reversion`, `crypto-scalp`. **All fail on Delta Exchange India costs.** Levels are real at 1-15 minutes (bounce odds 4-8 points above shuffled prices, more after each bounce), but bounces are a few bps and breaks overshoot; S/R features do not help a 4h forecast. Reversion and fair value gaps (research 234) fail too; fading a 5-minute liquidation flush is the one entry that beats random entries, but not Delta taker costs. Minute-level scalping (research 235, `make crypto-scalp`) fails too, also held 1 h and 4 h: BTC's median 1-minute move is 2.5 bps against a 14 bp taker round trip; only the hour-open move (C5) drifts, +16 bps over 4 h, about the fee.

**2026-12-17:** next-day big movers (ADR-229, research 236): two classifiers rank every liquid NSE stock by its chance of a 10% rise or fall tomorrow; top 5 hit 7.8% up / 2.7% down against 0.66% / 0.20% (2017-2023 walk-forward, AUC 0.79 / 0.81). Not tradeable bought at the close: -5 bps net on buyable stocks. `make big-movers` writes tonight's lists.

**2026-12-17:** top-down ML for the stock research agent (ADR-227, research 229 and 230, `make topdown-ml`). On the top 250 stocks, Dec 2021 to Dec 2026 (operator's window, all data), it makes 0.58 Sharpe at realistic fills against the linear book's 0.35, and 0.67 since 2007. PCA residuals, a neural net, a top-tenth classifier and their ensemble did not beat linear. Top 50: 0.35; midcaps (101-250): 0.41; smallcaps (251-350): 0.60 but a weak first half. Fixed: two in three stocks had no training target (HISTORY 2026-12-17). Next: 09:25 fills and forward paper (T-4754).

**2026-11-28:** plumbing for the first trading week (ADR-221): the live-price plan no longer crashes on weekdays (1 session in 15 measured before); option chain snapshots are scheduled; every launchd job keeps the Mac awake; paper books keep going when revised data adds a past trade; `make health` shows stuck books, live-price sessions and model access, and `make preopen-check` checks a trading morning; intraday autopilot survivors are priced at 09:20 before a gate entry. Models are down: Anthropic has no credit and Groq does not answer (T-4699).

**2026-11-28:** stock research agent (ADR-222, research 209): fourteen technical, flow, fundamental and futures signals in one walk-forward forecast; `make stock-research` writes tonight's ranked ideas with evidence (Screener page) and scores past lists forward. Neither book is tradeable yet: intraday makes 2.24 at official fills but -0.81 at 09:25 with spread and impact; swing -0.19. Found and fixed: sector neutralization never ran on real data (HISTORY 2026-11-28).

**2026-11-22:** fundamental_live (ADR-220): fundamentals from NSE XBRL filings only, last five years, for MarketMatrix, behind its own read-only API (`make fundamental-live-api`, port 8010). No Screener value is served; Screener feeds only a private mismatch report. The first fetch of all companies is running (T-4684); PDFs for the few filings without XBRL are next (T-4687).

**2026-11-17:** strategies and risk models are one file each (ADR-219): `strategies/daily/`, `strategies/intraday/`, `strategies/studies/`, `risk/sizing/`, `risk/limits/`, `risk/book/`. Behaviour unchanged (registry, weights, signals and sizing dumped before and after, byte-identical). Operator, once after merging: `make relock-moved` then `make relock-moved APPLY=1` (T-4680).

**2026-11-28:** India macro data, point-in-time (ADR-223, ADR-224, research 210): CPI, IIP and WPI from MoSPI's open API, timed by landing or the release calendar (values before 2026-11-28 are revised, S-079); RBI weekly forex, credit and M3 first prints, repo decisions and daily rates from rbi.org.in; named signals with a required `as_of` (`india_macro/signals.py`). `make india-macro` (nightly), `make india-macro-check`, `make india-macro-signals`. 2026-11-29: Dashboard → India → Economy shows them (ADR-225); release days barely move Nifty except GDP (1.23x) (research 211). Core sector (OEA), GST (GSTN) and daily power demand (Grid-India) added, timed by their own dates; the Economy tab refreshes itself and shows any signal in `signals.SIGNALS`; RBI policy decisions in its calendar (ADR-226, research 212). Power history back to 2013 is still landing (T-4741).

**2026-11-16:** the idea lab, the autopilot and the evolutionary search refuse an idea already tried with other numbers (ADR-209, `research/novelty.py`). Gap-audit issues (#152 to #159): searches rank on 2005-2023 only and hear of 2024-2025 as one recorded bit (ADR-210); a robustness battery runs before the gate (ADR-211; H-0168 and H-0175 fail it, research 198, T-4656); the generator eval scores the same on the Mac and in CI (ADR-212); every experiment names its data and commit, `make reproduce` (ADR-213); screens charge DP on delivery sells (HISTORY); the knowledge search knows fade = reversal (ADR-214). #160 (ADR-217): a commit to a protected file needs an `Operator-Ack:` trailer and then does not halt the agents; a halt is re-told at 2 h and 8 h (hourly `halt-watch` job, not yet loaded on the Mac); `make health` shows the halt and each agent's, the autopilot's and the experiment store's liveness.

**2026-11-15:** gate at PSR >= 0.50 (ADR-198); every daily and minute card rebacktested at 1x from 2005 / 2018-11 (`logs/rebacktest-2026-11-15/ranking-final.md`: 37 PROMOTE, 30 PAPER, 75 KILL of 142); look-ahead test (ADR-200) clean; official-open gap rules do not survive a 09:25 fill (HISTORY #95); Stocks on the Move, Weinstein and volatility targeting gated from 2005 (H-0251 to H-0253, HISTORY #96); LIQUIDBEES earns the T-bill rate in research runs (ADR-204). **Paused by the operator**; what is left and how to resume: `logs/rebacktest-2026-11-15/RESUME.md`.

*Last updated: 2026-11-15 (rebacktest, ADR-198 to ADR-203; before that 2026-11-14: combined signals, the forward shadow, fill prices and faster screens, ADR-192 to 195; agent features, IC, event studies and the agenda, ADR-191; traces and the research loop, ADR-190; before that the agent fund, ADR-171 to ADR-183). One page, and it stays one page: a summary, not a
log. What was built and when is in `docs/HISTORY.md` and `docs/DECISIONS/`;
what is open is in `TASKS.md`.*

---

## New session? Do these three things.

1. **`make verify`** — expect **8 of 8 green**. If `engine` (backtester
   self-test) or `chaos` (order path) is red, stop and fix it first.
2. **Read `docs/ARCHITECTURE.md`.** It explains the system and the maths.
3. **Do not edit `mandate.yaml` or `src/eulerlab/gates.py`.** They are
   operator-owned. Propose changes in writing.

---

## What is true today

- **Strategies page at realistic fills (ADR-205, 2026-11-16).** Daily intraday
  cards lead with the 09:25 → 15:10 Sharpe with spread and impact; the gate's
  and the official-fill figures sit under it. The page's luck bar at realistic
  fills is 1.76 (it was 3.34). KILL cards are off the default list. Every
  PROMOTE or PAPER now gets a stored report, factor cards included (ADR-206).

- **The gate (ADR-140, 2026-11-06).** The operator switched it to `simple`:
  net positive overall, in each half and at 2x costs; probabilistic Sharpe
  >= 0.95; positive in >= 60% of years. The strict bar (deflated Sharpe
  against 28 idea families, Romano-Wolf over Nifty, stress retention) is kept
  in `mandate.yaml` as `mode: strict`. A strategy that misses that but is
  profitable (PSR >= 0.80) gets **PAPER**: paper trading only (ADR-141).
  Ledger: 139 entries.
- **Under the simple gate (research 165):** PROMOTE H-0096, H-0098 (F&O
  ban-day short), H-0001, H-0020, H-0021, H-0022, H-0029; PAPER H-0023 to
  H-0028, H-0065, H-0052. All deploy to paper from Live → Deploy (ADR-142).
  Added 2026-11-07: PROMOTE **H-0103**, selling the BankNifty ATM straddle at
  the open on expiry day (net Sharpe 1.79, 6 of 6 years positive, research
  166, ADR-145); no paper book yet, and BankNifty expiries are monthly now
  (T-4486). PAPER **H-0118** (noon trend-day pullback) and **H-0115** (gap
  fade after a 15-minute turn): stock scalps at Zerodha 5x MIS size, ₹5 lakh
  a trade, net Sharpe 0.84 each (research 168, ADR-146); and **H-0121**
  (the pullback at 13:30) and **H-0124** (tight-range break), research 169.
  PROMOTE **H-0132**, the tug of war at MIS size (short the five liquid
  stocks with the highest 20-session overnight return, long the five lowest,
  09:20-15:10): net Sharpe 1.44, but 2024 lost 37% on margin (research 170).
  At 1x, PROMOTE **H-0146** (the tug of war only where today's gap agrees,
  ₹1 lakh a position): net Sharpe 1.57, 2024 -4% (research 171).
  On non-price data (research 172): PROMOTE **H-0160** (short a 3% rally
  made on low delivery, intraday) and **H-0153** (promoter buys held 20
  days); on every liquid NSE stock, daily bars (research 173), their forms
  H-0161 (9,867 trades 2016-2024, Sharpe 2.29, every year positive; strict
  bar passed except Romano-Wolf) and H-0162 PROMOTE, with stored reports
  (`make library-reports`). H-0161 has a paper book that skips the previous
  evening's ASM/GSM/trade-for-trade stocks (ADR-148); ASM history does not
  exist, so the backtest cannot check it (A-120). Also PROMOTE on every
  liquid NSE stock: **H-0168**, fade a 3% results-morning gap open to close
  (+48 bps net, 1,077 trades 2021-2024, Sharpe 1.91; research 176,
  re-gated after a bug fix, HISTORY #84). H-0161, H-0168 and H-0162 have
  paper books (ADR-148, ADR-149); none started. Research 178: PROMOTE
  **H-0187** (follow a 5% results reaction the next day, +67 bps net, Sharpe
  2.58, deflated 0.965; paper book built) and H-0185 (weak).
  The six earlier stock rules have paper books (`deploy/mis_book.py`, ADR-147); none started
  yet (T-4495). Since 2026-11-07 the operator's scope is NSE cash stocks only.
- **Holdout spent (ADR-143, 2026-11-06).** The operator read 2024-12 to
  2026-10 for these fifteen. 2016-2026: H-0001 Sharpe 1.28-1.55 (drawdown
  -44% to -63%), H-0098 1.72 (drawdown -10%), the other momentum cards
  0.57-1.12 with drawdowns of 35-60%. H-0065 and H-0096 skipped. No unseen data is left;
  paper trading is the only out-of-sample test. **No capital traded.**
- **Running on a server (ADR-163, ADR-164, 2026-11-12).** `EULERLAB_DATA_DIR` is
  the one setting for where data lives (unset: `data` under the repo, as before).
  The fourteen launchd jobs are a table in `eulerlab.jobs`; `make scheduler` runs it
  anywhere, catching up data jobs and skipping clock-tied ones it missed.
  `make health` is the one page. The live book's clock leaves a heartbeat and a
  dead-man switch in the kill-switch process trips the switch when it goes quiet
  (it cannot square off, S-060). `docker compose up -d` runs api, scheduler,
  killswitch and web; validated, not yet built or run (T-4553). The platform is
  to become multi-user, open source with a hosted subscription: issues #111-#132,
  storage design in ADR-165. With `EULERLAB_DATABASE_URL` set (after `make
  db-migrate db-import`), the trial ledger, the trials counter, the agent log
  and the order journals live in Postgres, where edits are refused by the table and a paper reset starts a new
  generation (ADR-166); unset, they stay files (T-4557 to T-4561). The nightly backup exports the
  database to B2 (T-4562); the kill-switch log stays a file (ADR-167).
  Login and roles exist (`EULERLAB_AUTH=on`, ADR-168); books, journals, ledger,
  trials, agent log and agent files are kept apart per workspace, and a
  workspace may tighten the gate but not loosen it (ADR-169, T-4563 to T-4568).
  Results, paper runs and model keys are per workspace too (ADR-170). Real
  money is still the default workspace only (T-4571).
- **Real money, armed from the workbench (ADR-162, 2026-11-09).** H-0194 (fade a
  3% no-news gap, 09:20 to 15:10, MIS) on Angel One: Live & Risk → Deployment,
  amount + leverage + loss cap, type DEPLOY, one session per deploy. Operator's
  size: ₹1,000 at 5x, one name, ₹150 loss cap: a plumbing test. H-0202 is not
  traded: its edge is the opening auction (research 184).
- **Strategies.** About 140 registered; 68 India daily strategies have stored
  reports and are about 3 independent bets (`make strategy-map`, HISTORY #44).
  Each declares its sizing: equal by default, its own weights when it says
  so, or a model (inverse-vol, HRP, min-variance); caps always apply (ADR-122).
  Intraday (research 153-169): 124 tests of day-trading and swing rules; H-0096, the
  BankNifty straddle H-0103, the tug of war H-0132 (5x) and H-0146 (1x) PROMOTE; four MIS stock scalps PAPER. Research 166-167 found Nifty
  and BankNifty futures rules make 1-6 bps gross against 4.4 bps cost, and
  stock fades after NSE queries have no edge. Before that, one passed:
  H-0096, short on the first F&O ban day (+33 bps net a trade, 2015-2024 daily
  version positive 8 of 10 years). Killed by the strict gate, PROMOTE under
  the simple gate (ADR-140, 2026-11-06); holdout unread; to paper (T-4478).
  A ₹1 lakh stock round trip costs 12.24 bps; no price-only rule cleared it.
  Also alive as a screen: the expiry-day Nifty straddle (H-0041, options,
  net Sharpe 0.95; T-4459). NSE reports were backfilled to 2021 for this.
- **Paper trading** runs forward with operator capital (`make paper-daily`),
  with loss limits that act: reduce-only at 10% drawdown, halt at 20%.
  Live is refused in code until the Kite adapter is proven (S-015).
  Six halted or stopped books were deleted on 2026-11-04 (archived to B2);
  Nifty calm-rise overnight has no book until you start one.
  A gate-promoted strategy is forward-testing once you start its paper
  deployment; it can go live only after meeting the mandate rule
  (ADR-117; mandate `forward_test:` 60 days, half the backtest Sharpe, -25%).
  `make kite-readonly` checks Kite without sending.
- **Data.** NSE equities, F&O, indices, delivery, FII/DII, deals and filings,
  Nifty minutes and option chains; about 4.5 GB mirrored to Backblaze B2,
  which is the store of record. `make daily` refreshes, uploads and prunes.
  Daily NSE files now reach back to 2000 (indices 2012, delivery 2002;
  research 194). Rebuilt 2000-2014 prices sit in a research-only history
  file (ADR-187 to ADR-189). Research starts 2005-01-01 (operator,
  2026-11-14); costs run from 2000, never cheaper than today (research 196).
- **Research autopilot (ADR-150, 2026-11-08).** Each evening in `make agents-ideas`,
  the autopilot writes about ten new NSE stock rules as engine specs, half
  intraday and half swing (Claude Sonnet, up to 5 requests a night, then Groq,
  then fixed rules). It
  commits them before any run and screens them in research 173's frame with
  bias checks. It gates clean survivors within 10 ledger entries a week, and
  stores a report and starts a paper book for each pass. It writes one
  research note. `intraday/rule_engine.py` reproduces research 176 exactly.
  Run it alone: `make agents-autopilot`. First batch (research 177): H-0174,
  H-0175, H-0178 PROMOTE, but H-0174 and H-0178 are H-0161's bet again
  (HISTORY #85; their paper books stopped); H-0175 paper-trades. A "new bet"
  check now keeps such repeats from the gate.
- **The agent fund (ADR-171 to ADR-183, 2026-11-13).** `config/constitution.yaml`
  is yours: Rs 1 lakh test capital, history to 2025-12-31 (every screen and
  the rule engine now read it there, ADR-184), 2026 the forward test, Rs 1,000 a month for paid models, and no agent on the live account
  (the file cannot say otherwise; `live_money` refuses any call from an
  agent's run). Built on it: resumable jobs, an experiment store with daily
  returns, a v2 rule language that refuses look-ahead when parsed, an
  evolutionary search, a decay monitor, a ladder from gate to live-price paper
  that ends at a list for you, a claim-linked knowledge base, nine agent roles
  with model routing, an on-call desk with reconciliation to reduce-only, an
  eight-line fund report, and role evals with held-out cases. `make scorecard`
  is the page. All unit-tested on made-up data; none run on real data or on
  the server yet (T-4577, T-4585 to T-4595).
- **Self-running organisation (ADR-152, ADR-153, 2026-11-08).** Agents read
  lessons (HISTORY, findings, your feedback) on every model request; two are
  enforced as code on the autopilot. A guardian after every run halts every
  agent if `mandate.yaml` or `gates.py` changes, suspends one that makes up
  figures, tells you when one fails three times running, and holds results too good to believe (H-0175).
  `make feedback TEXT=...` turns a rule into a lesson and anything else into a
  head's task. Live-price paper prices H-0161 and H-0175 picks on Kite quotes
  (Angel One's when Kite has no token, ADR-154) at 09:16 and 15:10 and measures the slippage the backtest hides;
  `make readiness` lists what each strategy still lacks for real money. Not
  run on real data yet (T-4524, T-4525).
- **AI agents.** Eight agents on one runtime with budgets, an inbox and a
  hash-chained log; none can reach the order path, gate or ledger. The market
  brief runs before the open, after the close and on closed days; it tells
  the last session, gives reasons for each signal, and forecasts the next
  session's range, close band and odds, scoring each forecast the day after
  (ADR-133). It ends with market and geopolitical news, its tone (a local
  model) and judged impact, and crash odds from history (ADR-134); news rules
  correct the tone and learn from each judgement, and each stock has a news
  tone (ADR-135). The idea lab
  writes and tests about 30 formula cards a day (`make agents-ideas`, ADR-111);
  cards trade only stocks with Rs 1 crore of turnover and a survivor must beat
  Nifty (ADR-112). A doctor checks every agent run and the engineering agent
  proposes fixes on its own branch for you to merge (ADR-113). Approving a lab
  survivor registers, validates and gates it; verdicts show under Gate runs
  (ADR-116). The agents are a company: you are CEO over three
  department heads, who are agents too. You give a head a task on the AI tab's
  Org chart (a family tree); it splits the task with Groq, or fixed rules if
  Groq cannot answer, checks each result, asks Groq to unstick a blocked one, and passes it up for you to close
  (ADR-124, `make agents-work`, `make agents-capabilities`). Goals are still
  proposed (T-4401). Model requests are paced to Groq's free per-minute limit
  (ADR-125); a knowledge question costs about 4 requests and 9,000 tokens.
  The research agent keeps every paper it reads in the library, drafts
  cards from the tradable ones and says why each other was not (ADR-126).
  A card naming a signal the library lacks is coded by engineering (Groq
  first, then Opus) as a pull request for you; once merged the lab tests it (ADR-127).
  Order is research → lab → engineering; the lab tests research's cards and, again
  since 2026-11-04, up to 30 of its own formula ideas a day, and the
  agents' memory goes to B2 every evening (ADR-128, `make agents-restore`).
  Research searches arXiv, OpenAlex, SSRN, NBER, CORE and Semantic Scholar and knows
  a paper under all its links, so none is read or added twice (ADR-129, ADR-131).
  The engineering agent fits Groq's free limit: it sends the failing function, not
  the whole file, and answers with exact edits (HISTORY #78).
  The data agent runs every two hours 06–20 IST and at 22:00: re-runs what is behind, uploads,
  deletes what B2 holds and merges what differs; a watchdog checks every agent's
  runs, tokens and tasks (ADR-132).
  Launchd jobs were not loaded until 2026-11-01 (T-4356); on that
  evening the agents, daily feed, fundamentals and idea lab jobs were loaded.
- **Workbench.** `make workbench` (or `make ui-fast` for the built UI):
  Today, Ideas, Strategies, Trade, Portfolio, Office.

---

## The commands that matter

```bash
make verify        # is the repo sound?      8 checks
make acceptance    # does each capability still work on real data?  11 checks
make workbench     # the UI on :3000, API on :8000
make daily         # refresh data, mirror to B2, prune local
```

**Two commands cost something permanent.** `make gate` and `make validate` each
append a trial to the ledger. Neither is in `verify` or `acceptance`. Do not
run them to check that they work (T-2609).

---

## Waiting on the operator

1. **T-906** — copy `config/contract_notes.example.json` to
   `contract_notes.json` with 20 real contract notes, to check every cost rate.
2. **T-4292** — seven decisions on judging books instead of single rules.
3. **T-4459** — gate H-0041 (expiry-day straddle), check its fills on minute data first, or leave it.
4. **T-4250** — the mandate's `min_t_statistic` is never checked by the gate.

## Known to be wrong, right now

- **Corporate actions since 2026-08-25, demergers and ETF unit splits** were
  not adjusted (885 false jumps; HISTORY 2026-12-18). The stale factors are fixed in
  code (ADR-228). 80 source-checked demergers, splits and ETF unit splits
  are added by hand (research 237). The Mac is correct only after T-4747.
  Ten ETFs still have their history split across two names (T-4751).
- **Sprint 8's IC figures** come from raw prices (T-1317).
- **Every cost rate** is from secondary sources (T-906). Market impact is not
  modelled (T-907).
- **Optimiser sweeps store no daily returns**, so the family bar and
  Romano-Wolf cannot see them; a tuned strategy can pass too easily (T-4301).
- **Sharpe has no risk-free rate** (A-083, T-4249).

`docs/STUBS.md` lists what is fake; `docs/ASSUMPTIONS.md` what is unverified;
`docs/HISTORY.md` the 80 times this project has been wrong.
