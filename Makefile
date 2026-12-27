.DEFAULT_GOAL := help
empty :=
space := $(empty) $(empty)

.PHONY: gate-retry live-trader live-trader-alone india-macro india-macro-due india-macro-backfill power-backfill india-macro-check india-macro-signals india-macro-study fundamental-live-fetch fundamental-live-build fundamental-live-api factors-weekly legacy-isin angel-history angel-rescale angel-backfill-supervise topdown-screen angel-readonly angel-proof agents-autopilot live-shadow-plan live-shadow-open live-shadow-close live-shadow-evening live-shadow-summary readiness lessons-seed lessons feedback guardian agents-resume rule-engine-check ladder oncall fund-report agent-evals agent-evals-trend agents-evolve fast-eval-bench llm-probe full-history nse-reports-intraday option-iv stock-fo minute-six news-intraday tug-of-war option-signals cash-volume cash-events in-play-variants cash-five move-cost-map minute-scalps results-gap-fade expiry-straddle fundamentals-annual screener-models screener data-merge-back agents-watchdog kite-readonly strategy-map board-meetings holidays handbook knowledge-keeper metrics-normals metrics-accept nse-reports market-reports index-minute depth-record depth-day upload-verified help install verify daily daily-run india-live feed coverage test lint fmt types docs-check state acceptance montecarlo tweezer-report india-papers github-daily evidence-daily events-daily tune-sharpe-momentum paper-daily nifty-options options-strategies intraday-papers india-intraday stock-intraday stock-intraday-candidates company-github-intraday github-followup-intraday github-momentum-pullback-intraday inside-bar-intraday github-keltner-intraday github-donchian-intraday github-pivot-intraday github-engulfing-intraday github-momentum-burst-intraday github-rsi2-intraday india-five-intraday nse-earnings-announcements gold-stock-intraday-screen gold-stock-intraday-optimize cost-aware-ml-intraday mcx-gold-minute mcx-gold-backtest angel-mcx-gold-minute library-sync upload-tree fundamentals-update fundamentals-run gap-forecast gap-signal telegram-bot ingest-nse-daily market-history rebuild-ohlc session-studies chaos paper api ui ui-fast workbench-dev web-check results-pull results-dedupe workbench attribution kill-status kill-stop reconcile-book mcx-instruments mcx-index-minute data-quality agent agents agent-brief agents-preopen agents-close agents-weekly agents-ideas agents-work agents-backup agents-restore papers-duplicates agents-capabilities agent-fix-apply relock relock-moved quantpedia-sync agent-eval ask-eval corrections find-eval agent-skills fii-dii fii-dii-history microstructure-five microstructure-five-futures microstructure-five-b2 fyers-auth fyers-expired-fo db-migrate db-import db-export db-restore account scorecard agenda reprice realistic-sharpe combine forward-shadow forward-haircut agent-replay agent-research robust-battery reproduce reproduce-check agents-halt-watch replication-queue option-chain preopen-check stock-research stock-research-fit crypto-sr crypto-sr-swing crypto-sr-quality crypto-sr-features crypto-reversion crypto-scalp crypto-fast-window auction-adr crypto-flush-versions crypto-flush-versions-crash low-fee-scalps gold-orb-gap big-movers adjust-audit adjusted-panel topdown-ml event-day-rules agents-tidy agents-stop agents-start fair-value-market fair-value-study

help:
	@echo "EulerLab — targets"
	@echo ""
	@echo "  make install      create the venv and install pre-commit hooks (once)"
	@echo "  make verify       run every gate and print the table   <- the one you need"
	@echo "  make acceptance [ALL=1]  every sprint's capability, on the real data"
	@echo ""
	@echo "  -- the workbench --"
	@echo "  make api          start the strategy API on :8000"
	@echo "  make ui           start the web interface on :3000 (needs make api)"
	@echo "  make ui-fast      the same, built once: loads far faster, no live edits"
	@echo "  make workbench    both at once"
	@echo "  make test         pytest only"
	@echo "  make lint         ruff check + format check"
	@echo "  make fmt          apply ruff fixes and formatting"
	@echo "  make install-lite without the news tone model; make remove-news / install-news"
	@echo "  make types        mypy --strict"
	@echo "  make docs-check   fail if src/ changed without docs"
	@echo "  make state        print where the project is"
	@echo ""
	@echo "  make ingest-eod FROM=2015-01-01 [TO=YYYY-MM-DD]"
	@echo "                    download NSE equity + F&O bhavcopy into data/landing/"
	@echo "  make check-landing  re-hash every landed file; proves nothing changed"
	@echo "  make kite-login   obtain a Kite access token (expires 6 AM daily)"
	@echo "  make kite-readonly  check the Kite connection through the adapter; sends nothing"
	@echo "  make fyers-auth   log in to FYERS and save today's access token in .env"
	@echo "  make fyers-expired-fo UNDERLYING=NSE:RELIANCE-EQ FROM=YYYY-MM-DD TO=YYYY-MM-DD"
	@echo "                    fetch approved expired stock-futures 1-minute candles"
	@echo "  make microstructure-five-futures [FROM=...] [EVAL_FROM=...] [TO=...]"
	@echo "                    fetch, normalize, and backtest frozen strategy micro-05"
	@echo "  make microstructure-five-b2  retry B2 upload of the raw and derived micro-05 data"
	@echo "  make nse-reports [FROM=date]  NSE deals, ban list, SLBM, MTF, insider, SAST; to B2"
	@echo "  make index-minute [YEARS=1]   NIFTY 50 / BANK / VIX minute bars; to B2"
	@echo "  make depth-day                record Nifty 50 five-level depth until 15:31; to B2"
	@echo "  make mcx-instruments  fetch today's MCX instrument master and mirror to B2"
	@echo "  make mcx-gold-minute  fetch current Gold futures minutes and mirror to B2"
	@echo "  make mcx-gold-backtest run the frozen MCX Gold rule with costs"
	@echo "  make ingest-oi FROM=2020-01-01 [TO=...]"
	@echo "                    backfill NSE participant-wise F&O open interest"
	@echo "  make ingest-minute [YEARS=5] [LIMIT=n]"
	@echo "                    backfill 1-minute candles for config/universe_top250.txt"
	@echo "  make live-trader  the trading process: real orders, only for a session armed on the Live tab"
	@echo "  make angel-history [FROM=2018-11-01]"
	@echo "                    Angel minute history before Kite's, into angel_minute_history"
	@echo "  make angel-rescale  Kite/Angel factors that join the history to Kite's prices"
	@echo "  make sync-cloud [DRY=1] [VERIFY=1]"
	@echo "                    mirror the landing zone to Backblaze B2"
	@echo "  make restore-local [--segment cm] pull pruned files back from B2"
	@echo "  make prune-local [DRY=1]"
	@echo "                    delete local files B2 has confirmed (frees disk)"
	@echo "  make build-master   build and persist the security master from B2"
	@echo "  make test-lookahead the adversarial firewall suite"
	@echo "  make provenance   show which data is point-in-time and which is not"
	@echo "  make check-master   security master acceptance checks"
	@echo "  make sync-supervisor  keep the mirror complete, restart sync if it dies"
	@echo "  make sync-until-complete"
	@echo "                    loop sync until every tree is mirrored, then prune"
	@echo "  make sync-and-prune"
	@echo "                    sync then prune - the normal way to run these two"
	@echo "  make ingest-fundamentals [LIMIT=n]"
	@echo "                    fetch screener.in fundamentals for the universe"
	@echo "  make ingest-corp-actions [FROM_YEAR=2015] [TO_YEAR=2026]"
	@echo "                    fetch NSE dividends, bonuses, splits, rights"
	@echo "  make check-costs    transaction cost model acceptance checks"
	@echo "  make check-adjust   adjustment engine acceptance checks"
	@echo "  make reconcile [DAYS=n]  bhavcopy vs Kite minute bars, two vendors"
	@echo "  make quality-options [DAYS=n] [UNDERLYING=NIFTY]"
	@echo "                    option-chain no-arbitrage checks"
	@echo "  make quality [ROWS=n] [LIMIT=n]"
	@echo "                    data quality report; ROWS=n also checks price rows"
	@echo "  make research [CRITIC=H-0002]  the loop: cards, critic, gate verdicts"
	@echo "  make scout [PROPOSE=n]   what would searching cost? then draft cards"
	@echo "  make paper-agent TOPIC='...' [LIMIT=5]  find papers, draft cards, stop for approval"
	@echo "  make paper-agent-approve DRAFT=<folder>  move one draft to hypotheses/ and the library"
	@echo "  make quantpedia-sync [LIMIT=50]  land Quantpedia's strategy catalogue (needs a key in .env)"
	@echo "  make data-quality       grade every dataset against the data quality contract"
	@echo "  make fii-dii            capture today's FII/DII cash flows from NSE"
	@echo "  make fii-dii-history    backfill FII/DII history from aggregators (MONTHS=12)"
	@echo "  make india-macro        CPI/IIP/WPI (MoSPI), RBI, fuel, core sector, GST and power demand; then checks"
	@echo "  make power-backfill     Grid-India daily power reports from 2013, a year at a time, to B2"
	@echo "  make india-macro-due    fetch only what the release calendar says is out and not held (DRY=1: just say)"
	@echo "  make india-macro-signals  the macro signals as of now (AS_OF=2024-06-01T09:15:00+05:30)"
	@echo "  make india-macro-study  how much Nifty moves on each kind of release day"
	@echo "  make agents             list the agents, on or off"
	@echo "  make agent NAME=<agent> [ARGS='k=v ...']  run one agent now"
	@echo "  make agent-brief NAME=<agent|all> TEXT='...'  give an agent standing context"
	@echo "  make agents-preopen / agents-close / agents-weekly  the scheduled agent batches"
	@echo "  make agents-ideas             research, then the idea lab, then engineering; memory to B2 (daily, 17:00 IST)"
	@echo "  make agents-backup            the agents' memory, drafts, papers and trial ledger to B2 (DRY=1 to preview)"
	@echo "  make agents-restore           download that memory back, only into empty folders"
	@echo "  make papers-duplicates        list library papers that look like one paper (changes nothing)"
	@echo "  make agents-work              heads split and check tasks, then due tasks run (ADR-124)"
	@echo "  make agents-capabilities      can every agent do the work it may be given?"
	@echo "  make gate-retry               test again the approved strategies that stopped before the gate"
	@echo "  make agent-fix-apply ID=...   merge a fix the engineering agent made and proved"
	@echo "  make knowledge-keeper [MODE=weekly]  refresh metric normals, watch SEBI/RBI/NSE, draft page updates"
	@echo "  make metrics-normals          recompute what is normal for each metric"
	@echo "  make board-meetings           capture today's NSE board-meeting intimations (results calendar)"
	@echo "  make holidays                 fetch this year's NSE trading holidays (the brief skips them)"
	@echo "  make handbook                 rebuild the Market Handbook (workbench /handbook.html)"
	@echo "  make metrics-accept DRAFT=... apply an approved draft page to docs/METRICS"
	@echo "  make agent-eval [ONLY=skeptic|knowledge]  score agents; one that makes up a figure is switched off"
	@echo "  make relock DEPLOYMENT=<id> NOTE='...'  accept a strategy's changed code after review"
	@echo "  make gate-acceptance    feed the gate 3 overfit strategies; all must die"
	@echo "  make gate H=H-0001      apply the mandate; PROMOTE or KILL"
	@echo "  make validate H=H-0001  overfitting battery: CPCV, DSR, PBO, MinBTL"
	@echo "  make test-engine    engine self-tests  <- the most important gate"
	@echo "  make backtest STRAT=rank FEATURE=momentum_12_1"
	@echo "                    Tier B event-driven + reconciliation against Tier A"
	@echo "  make backtest-fast STRAT=rank FEATURE=momentum_12_1 [COMPARE=1]"
	@echo "                    Tier A vectorised backtest (screening only)"
	@echo "  make ic FEATURE=momentum_12_1 [HORIZON=21] [ALL=1]"
	@echo "                    information coefficient tear sheet"
	@echo "  make build-panel [FROM=2023-01-01]  adjusted price panel for features"
	@echo "  make build-factors [OUT=dir]  build price + total-return adjustment factors"
	@echo "  make factors-weekly  refresh this year's corporate actions; rebuild factors if no earlier row changes"
	@echo "  make adjust-audit    one-day price jumps no corporate-action factor explains (ADR-228)"
	@echo "  make adjusted-panel  write the corrected price series beside the raw panel (ADR-228)"
	@echo "  make legacy-isin STAGING=.. OUT=..  ISINs for pre-2011 rows by symbol-change chain"
	@echo "                    (cached and resumable; see RUNBOOKS/b2-transaction-cap.md)"
	@echo ""
	@echo "  -- order path (sprints 19-28) --"
	@echo "  make tweezer [UNIVERSE=nifty50|nifty100|nifty250] [DAY=YYYY-MM-DD]"
	@echo "                    intraday Tweezer Bottom scan; defaults to nifty50"
	@echo "  make montecarlo [FEATURE=... DAYS=n]  drawdown path risk + Sharpe interval"
	@echo "  make chaos        kill it mid-order and check it tells the truth"
	@echo "  make kill-status  is the kill switch tripped, and why"
	@echo "  make delta-stop   cancel and close everything on the real Delta account"
	@echo "  make delta-demo-check  try every kind of order on Delta's demo account"
	@echo "  make broker-check BROKER=dhan   read a broker account once (zerodha, angel)"
	@echo "  make broker-stop  cancel orders and close same-day trades at the Indian brokers"
	@echo "  make dhan-options-check  read Dhan's option chain, margin and account once, no order"
	@echo "  make kill-stop REASON=\"...\"   stop trading now"
	@echo "  make paper [FEATURE=... DAYS=n SLIPPAGE=25]"
	@echo "                    run a strategy through the OMS against a paper broker"
	@echo "  make attribution [FRICTIONLESS=1]"
	@echo "                    reality gap: paper vs the backtest that authorised it"
	@echo "  make reconcile-book  broker positions vs ours; the broker wins"
	@echo ""
	@echo "  make daily        refresh everything + sync + prune (schedulable)"
	@echo "  make india-live   Indian data from 15:31, retried until in (schedulable)"

# Installs run again only when their lockfile changes (HISTORY 2026-11-14, installs). A marker
# file under .make/ (gitignored) remembers the last install; make compares its
# time with pyproject.toml + uv.lock, web/package*.json and the hook config.
# A missing .venv or web/node_modules always reinstalls. FORCE=1 reinstalls anyway.
STAMP := .make
PY_ALWAYS := $(if $(or $(FORCE),$(if $(wildcard .venv/pyvenv.cfg),,missing)),_always,)
WEB_ALWAYS := $(if $(or $(FORCE),$(if $(wildcard web/node_modules/.package-lock.json),,missing)),_always,)
HOOK_ALWAYS := $(if $(or $(FORCE),$(if $(wildcard .git/hooks/pre-commit),,missing)),_always,)

.PHONY: _always install-lite install-news remove-news
_always:

# Everything this machine runs: the news tone model (ADR-135) and scikit-learn for
# the screener's tree ranker (ADR-136), which holds nothing without it.
# --inexact: keeps extras added by hand (crypto); it only adds, never removes.
install: $(STAMP)/py-full $(STAMP)/web $(STAMP)/hooks
	@echo "install: up to date (FORCE=1 reinstalls)"

# Without the news tone model (about 1.2 GB): the brief lists headlines unscored.
# This one stays exact: removing the model is its job.
install-lite: $(STAMP)/py-lite $(STAMP)/web $(STAMP)/hooks
	@echo "install-lite: up to date (FORCE=1 reinstalls)"

$(STAMP)/py-full: pyproject.toml uv.lock $(PY_ALWAYS)
	uv sync --inexact --extra dev --extra web --extra news --extra research-ml --extra angel --extra db
	@mkdir -p $(STAMP) && rm -f $(STAMP)/py-lite && touch $@

$(STAMP)/py-lite: pyproject.toml uv.lock $(PY_ALWAYS)
	uv sync --extra dev --extra web --extra db
	@mkdir -p $(STAMP) && rm -f $(STAMP)/py-full && touch $@

$(STAMP)/web: web/package.json web/package-lock.json $(WEB_ALWAYS)
	cd web && npm install --silent
	@mkdir -p $(STAMP) && touch $@

$(STAMP)/hooks: .pre-commit-config.yaml $(HOOK_ALWAYS)
	uv run pre-commit install
	@mkdir -p $(STAMP) && touch $@

# Add or remove only the news tone model; nothing else changes.
install-news:
	uv sync --inexact --extra news

remove-news:
	uv pip uninstall transformers torch
	@rm -f $(STAMP)/py-full

verify:
	@uv run python tools/verify.py

# Tests run in parallel, one worker per test file (ADR-196). SERIAL=1 runs
# them in one process, for a failure that may come from sharing.
PYTEST_PARALLEL := $(if $(SERIAL),,-n auto --dist loadfile)

test:
	uv run pytest $(PYTEST_PARALLEL)

lint:
	uv run ruff check .
	uv run ruff format --check .

fmt:
	uv run ruff check --fix .
	uv run ruff format .

types:
	uv run mypy

docs-check:
	uv run python tools/docs_check.py

state:
	@uv run python tools/state.py

ingest-eod:
	@test -n "$(FROM)" || (echo "usage: make ingest-eod FROM=2015-01-01 [TO=2026-08-18]"; exit 2)
	uv run python -m eulerlab.ingest.nse_eod --from $(FROM) $(if $(TO),--to $(TO),)

check-landing:
	@uv run python -m eulerlab.ingest.verify_landing

kite-login:
	@uv run python -m eulerlab.broker.kite_login

kite-readonly:
	@uv run python -m eulerlab.broker.kite_check

ingest-oi:
	@test -n "$(FROM)" || (echo "usage: make ingest-oi FROM=2020-01-01 [TO=2026-08-18]"; exit 2)
	uv run python -m eulerlab.ingest.backfill_oi --from $(FROM) $(if $(TO),--to $(TO),)

ingest-minute:
	uv run python -m eulerlab.ingest.backfill_minute $(if $(YEARS),--years $(YEARS),) $(if $(LIMIT),--limit $(LIMIT),)

sync-cloud:
	uv run python -m eulerlab.ingest.sync_cloud $(if $(DRY),--dry-run,) $(if $(VERIFY),--verify,)

restore-local:
	uv run python -m eulerlab.ingest.restore_local $(ARGS)

# Mirror data/derived to B2; DROP=path deletes one derived file once B2 holds
# it at the same size and SHA-256.
sync-derived:
	uv run python -m eulerlab.ingest.sync_derived $(if $(DRY),--dry-run,) $(foreach f,$(DROP),--drop $(f))

prune-local:
	uv run python -m eulerlab.ingest.prune_local $(if $(DRY),--dry-run,)

# Upload only the named landing folders: `make upload-tree TREES="nse crypto"`.
# Lists only their part of the bucket. What `make daily` runs after each
# download. DELETE=1 then removes the local files the bucket holds at the same
# size. DRY=1 reports and changes nothing.
# Merge local files that differ from the bucket into it, every row once at its
# earliest knowledge time, then delete them (ADR-132). DRY=1 changes nothing.
data-merge-back:
	@uv run python -m eulerlab.ingest.merge_back $(if $(DRY),--dry-run,) $(if $(LIMIT),--limit $(LIMIT),)

# Every agent's runs, model use and tasks over the last day (ADR-132).
agents-watchdog:
	@uv run python -m eulerlab.agents.runtime watchdog

upload-tree:
	@echo "   upload$(if $(DELETE), then delete local,): $(TREES)"
	@uv run python -m eulerlab.ingest.sync_cloud --only $(TREES) $(if $(DELETE),--then-delete,) $(if $(DRY),--dry-run,)

# Company fundamentals: download, upload to B2, delete the local copies.
# Weekly from launchd (`make schedule ACTION=install JOB=fundamentals`) and
# on demand from here. Takes hours. It holds its own lock, not the feed lock,
# so the nightly job and "Update all data" are not held up by it.
# LIMIT=n fetches only n companies.
fundamentals-update:
	@uv run python -m eulerlab.ingest.filelock fundamentals -- $(MAKE) --no-print-directory fundamentals-run

fundamentals-run:
	@echo "== fundamentals =="
	-uv run python -m eulerlab.fundamentals.backfill $(if $(LIMIT),--limit $(LIMIT),)
	@$(MAKE) --no-print-directory upload-tree TREES="fundamentals" DELETE=1
	-@$(MAKE) --no-print-directory fundamentals-annual

# What the market pays for a company's figures, by industry: the company page's
# fair value reads it (ADR-292). The nightly run asks with DUE=1, which rebuilds
# only when the last build is two weeks old, and tries again the next evening if it failed.
fair-value-market:
	@uv run python -m eulerlab.fair_value.market $(if $(DUE),--due,)

# The same, then tested by industry, on past years and beside analysts' targets.
fair-value-study:
	@uv run python -m eulerlab.fair_value.market --study

build-master:
	uv run python -m eulerlab.master.build_master $(if $(DAILY),--cadence daily,)

# Current Kite MCX instruments plus their immutable raw response in B2's nse/mcx/ prefix.
mcx-instruments:
	uv run python -m eulerlab.ingest.kite_mcx
	@$(MAKE) --no-print-directory upload-tree TREES="mcx"

provenance:
	@uv run python -m eulerlab.bitemporal.provenance $(if $(MANIFEST),--manifest $(MANIFEST),)

test-lookahead:
	@uv run pytest tests/test_lookahead.py tests/test_provenance.py tests/test_survivorship.py --no-header -q

check-master:
	@uv run python -m eulerlab.master.check

sync-until-complete:
	@./tools/sync_until_complete.sh

sync-supervisor:
	@./tools/sync_supervisor.sh

sync-and-prune: sync-cloud prune-local

ingest-fundamentals:
	uv run python -m eulerlab.fundamentals.backfill $(if $(LIMIT),--limit $(LIMIT),)

ingest-corp-actions:
	uv run python -m eulerlab.corp_actions.feed $(if $(FROM_YEAR),--from-year $(FROM_YEAR),) $(if $(TO_YEAR),--to-year $(TO_YEAR),)

reconcile:
	@uv run python -m eulerlab.quality.reconcile_run $(if $(DAYS),--days $(DAYS),) $(if $(SYMBOLS),--symbols $(SYMBOLS),)

quality-options:
	@uv run python -m eulerlab.options.run $(if $(DAYS),--days $(DAYS),) $(if $(UNDERLYING),--underlying $(UNDERLYING),) $(if $(UNTRADED),--include-untraded,)

quality:
	@uv run python -m eulerlab.quality.run $(if $(ROWS),--rows $(ROWS),) $(if $(LIMIT),--limit $(LIMIT),) $(if $(SUPPRESSED),--show-suppressed,)

check-costs:
	@uv run python -m eulerlab.costs.check

check-adjust:
	@uv run python -m eulerlab.corp_actions.check

research:
	@uv run python -m eulerlab.research.orchestrator $(if $(CRITIC),--critic $(CRITIC),) $(if $(LIBRARY),--library,)

scout:
	@uv run python -m eulerlab.research.scout $(if $(PROPOSE),--propose $(PROPOSE),) $(if $(DRAFT),--draft "$(DRAFT)",) $(if $(SOURCE),--source $(SOURCE),)

paper-agent:
	@uv run python -m eulerlab.research.paper_agent --topic "$(TOPIC)" $(if $(LIMIT),--limit $(LIMIT),) $(if $(SOURCES),--sources $(SOURCES),) $(if $(MODEL),--model $(MODEL),)

paper-agent-approve:
	@test -n "$(DRAFT)" || (echo "usage: make paper-agent-approve DRAFT=research/agent_drafts/<run>/<paper>"; exit 2)
	@uv run python -m eulerlab.research.paper_agent --approve "$(DRAFT)"

paper-agent-list:
	@uv run python -m eulerlab.research.paper_agent --list

quantpedia-sync:
	@uv run python -m eulerlab.research.quantpedia $(if $(LIMIT),--limit $(LIMIT),)

# --- the agent network (ADR-085) and the data quality contract (ADR-086) ---
data-quality:
	@uv run python -m eulerlab.quality.contract

agents:
	@uv run python -m eulerlab.agents.runtime

agent:
	@test -n "$(NAME)" || (echo "usage: make agent NAME=<agent> [ARGS='key=value ...']"; exit 2)
	@uv run python -m eulerlab.agents.runtime $(NAME) $(foreach a,$(ARGS),--arg $(a))

agent-brief:
	@test -n "$(NAME)" -a -n "$(TEXT)" || (echo "usage: make agent-brief NAME=<agent|all> TEXT='...'"; exit 2)
	@uv run python -m eulerlab.agents.briefs $(NAME) "$(TEXT)"

agents-preopen:
	-@uv run python -m eulerlab.agents.runtime data
	-@uv run python -m eulerlab.agents.runtime operations
	-@uv run python -m eulerlab.agents.runtime market_brief
	-@uv run python -m eulerlab.agents.runtime head_research
	-@uv run python -m eulerlab.agents.runtime head_platform
	-@uv run python -m eulerlab.agents.runtime head_portfolio
	-@uv run python -m eulerlab.agents.work
	-@uv run python -m eulerlab.agents.runtime watchdog
	-@uv run python -m eulerlab.oncall
	-@uv run python -m eulerlab.fund_report --send

knowledge-keeper:
	@uv run python -m eulerlab.agents.runtime knowledge_keeper $(if $(MODE),--arg mode=$(MODE),)

board-meetings:
	@uv run python -m eulerlab.ingest.board_meetings

holidays:
	@uv run python -m eulerlab.ingest.holidays

handbook:
	@uv run python tools/render_metrics_handbook.py

metrics-normals:
	@uv run python -m eulerlab.metrics_library.normals

metrics-accept:
	@uv run python -m eulerlab.agents.workers.knowledge_keeper $(DRAFT)

agents-close:
	-@uv run python -m eulerlab.agents.runtime data
	-@uv run python -m eulerlab.agents.runtime operations
	-@uv run python -m eulerlab.agents.runtime portfolio
	-@uv run python -m eulerlab.deploy.ladder
	-@uv run python -m eulerlab.agents.runtime knowledge_keeper
	-@uv run python tools/render_metrics_handbook.py
	-@uv run python -m eulerlab.agents.runtime content
	-@uv run python -m eulerlab.agents.runtime engineering --arg mode=quality
	-@uv run python -m eulerlab.agents.runtime watchdog

agents-weekly:
	-@uv run python -m eulerlab.agents.evaluate
	-@uv run python -m eulerlab.agents.skills --improve
	-@uv run python -m eulerlab.research.quantpedia
	-@uv run python -m eulerlab.agents.runtime knowledge_keeper --arg mode=weekly
	-@uv run python -m eulerlab.agents.runtime knowledge
	-@uv run python -m eulerlab.agents.runtime engineering

# Research, then the idea lab, every day (ADR-110). The lab reads the research
# agent's new drafts; research reads the lab's feedback from the day before.
# In order (ADR-128): research finds papers and drafts ideas, the lab backtests
# what it can build, then the work runner hands the rest to engineering and
# runs it, and the day's memory goes to B2.
# The research autopilot alone (ADR-150): write, pre-register, screen, gate, write up.
agents-autopilot:
	@uv run python -m eulerlab.research.autopilot

# Move each gated strategy along the incubation ladder, or SHOW=1 to only print it (ADR-179).
ladder:
	@uv run python -m eulerlab.deploy.ladder $(if $(SHOW),--show,)

# On-call: dead letters get an allowlisted fix or a ticket; paper books reconciled (ADR-182).
oncall:
	@uv run python -m eulerlab.oncall

# The daily fund report; SEND=1 also sends its eight lines to Telegram (ADR-182).
fund-report:
	@uv run python -m eulerlab.fund_report $(if $(SEND),--send,)

# Evals per role on public and held-out cases; BASELINE=1 stores today's as baseline (ADR-183).
# MODEL=1 also asks the scout's and engineer's routed models (paid for the engineer, ADR-197).
agent-evals:
	@uv run python -m eulerlab.agents.evals $(if $(BASELINE),--baseline,) $(if $(MODEL),--model,)

# Each role's eval scores over time, marking a run below its baseline or floor (ADR-197).
agent-evals-trend:
	@uv run python -m eulerlab.agents.evals --trend

# Model requests in full (#165): RUN=<run id> lists a run's traces; TRACE=<id> sends one
# again, with PROVIDER=<name> or SYSTEM_FILE=<path> to compare, and prints the diff.
agent-replay:
	@uv run python -m eulerlab.llm.trace $(if $(TRACE),--trace $(TRACE),) $(if $(RUN),--run $(RUN),) $(if $(PROVIDER),--provider $(PROVIDER),) $(if $(SYSTEM_FILE),--system-file $(SYSTEM_FILE),)

# The research agenda (#164): no arguments lists it; ASK="..." WHY="..." adds a question;
# CLOSE=<id> STATUS=answered|dead|open NOTE="..." closes or reopens one.
agenda:
	@uv run python -m eulerlab.research.agenda $(if $(ASK),--ask "$(ASK)",) $(if $(WHY),--why "$(WHY)",) $(if $(CLOSE),--close $(CLOSE),) $(if $(STATUS),--status $(STATUS),) $(if $(NOTE),--note "$(NOTE)",)

# Many weak signals as one walk-forward book (#155): FORMULAS="f1;f2;..." KIND=swing|intraday
# HOLD=5 METHOD=ic|ridge. Recorded as one screen in the experiment store.
combine:
	@uv run python -m eulerlab.research.combine $(foreach f,$(subst ;, ,$(subst $(space),__,$(FORMULAS))),--formula "$(subst __, ,$(f))") --kind $(or $(KIND),swing) --hold $(or $(HOLD),5) --method $(or $(METHOD),ic)

# Research 176's rules under the fill-price model (#119): spread and impact on top of the
# official prints; MINUTE=1 uses minute VWAPs as the reference, K= sets the impact coefficient.
reprice:
	@uv run python -m eulerlab.intraday.fill_price $(if $(MINUTE),--minute,) $(if $(K),--k $(K),)

# The Strategies list's headline Sharpe at fills an order could get (ADR-205).
realistic-sharpe:
	@uv run python -m eulerlab.research.realistic_sharpe

# Every screened rule scored forward each evening, compute only (#156); then the haircut report.
# The robustness battery (#158, ADR-211) on cards with an engine rule, on discovery data:
# make robust-battery CARDS="H-0168 H-0175". Each run is a `robust` row in the experiment store.
robust-battery:
	@uv run python -m eulerlab.validation.robust_battery $(CARDS) $(if $(OUT),--out $(OUT),)

# Re-run one experiment-store row and say what moved, with the data and code it was made on (#154).
reproduce:
	@uv run python -m eulerlab.research.reproduce $(ID)

reproduce-check:
	@uv run python -m eulerlab.research.reproduce --check

# Papers whose data is here with no card in the paper's own form (#159, ADR-215). Report only.
replication-queue:
	@uv run python -m eulerlab.research.knowledge

forward-shadow:
	@uv run python -m eulerlab.research.forward_shadow $(if $(LIMIT),--limit $(LIMIT),)

forward-haircut:
	@uv run python -m eulerlab.research.forward_shadow --report

# One night of the evolutionary search; survivors join the autopilot's gate queue (ADR-177).
agents-evolve:
	@uv run python -m eulerlab.research.evolve

# The engine reproduces research 176's ten published results (about three minutes).
rule-engine-check:
	@RULE_ENGINE_REPRO=1 uv run pytest -q tests/test_research_autopilot.py tests/test_lang_fast_eval.py -k reproduce

# What a model remembers of past index closes, by month, beside its published cutoff (ADR-176).
llm-probe:
	@uv run python -m eulerlab.llm.cutoff --provider $(PROVIDER)

# How many candidate rules an hour the fast evaluator scores on this machine (ADR-175);
# WORKERS=0 uses every core (ADR-195).
fast-eval-bench:
	@uv run python -m eulerlab.research.fast_eval --count $(or $(COUNT),1000) --workers $(or $(WORKERS),1)

agents-ideas:
	-@uv run python -m eulerlab.agents.lessons seed
	-@uv run python -m eulerlab.agents.runtime head_research
	-@uv run python -m eulerlab.agents.runtime head_platform
	-@uv run python -m eulerlab.agents.runtime head_portfolio
	-@uv run python -m eulerlab.agents.work
	-@uv run python -m eulerlab.agents.runtime research
	-@uv run python -m eulerlab.research.autopilot
	-@uv run python -m eulerlab.agents.runtime lab
	-@uv run python -m eulerlab.agents.work
	-@uv run python -m eulerlab.agents.runtime watchdog
	-@uv run python -m eulerlab.ingest.memory_backup

# The agent company's working day (ADR-124): each head checks finished tasks,
# splits yours (model first, fixed rules if not) and plans its agents' day;
# then the work runner turns hand-offs into tasks and runs the ones that may
# start by themselves. Also inside agents-preopen and agents-ideas.
papers-duplicates:
	@uv run python -m eulerlab.research.paper_agent --duplicates

agents-backup:
	@uv run python -m eulerlab.ingest.memory_backup $(if $(DRY),--dry-run,)

agents-restore:
	@uv run python -m eulerlab.ingest.memory_backup --restore

agents-work:
	-@uv run python -m eulerlab.agents.runtime head_research
	-@uv run python -m eulerlab.agents.runtime head_platform
	-@uv run python -m eulerlab.agents.runtime head_portfolio
	-@uv run python -m eulerlab.agents.work

# Clear stuck tasks: cancel old repeats, put back what only waited for a model (ADR-242).
# Prints the plan; APPLY=1 does it. Never cancels a task you created.
agents-tidy:
	@uv run python -m eulerlab.agents.tidy $(if $(APPLY),--apply,)

# Stop every agent after its current step, and open the office again (ADR-243).
# The same as the office page's button, for when the page is not running.
agents-stop:
	@test -n "$(REASON)" || (echo 'usage: make agents-stop REASON="why"'; exit 2)
	@uv run python -m eulerlab.agents.controls stop --reason "$(REASON)"

agents-start:
	@uv run python -m eulerlab.agents.controls start --reason "$(REASON)"

# Can every agent do the work it may be given? Reads definitions and worker
# source; runs nothing.
agents-capabilities:
	@uv run python -m eulerlab.agents.capabilities

# Merge one engineering-agent fix branch into the checked-out branch (ADR-113).
agent-fix-apply:
	@test -n "$(ID)" || (echo "usage: make agent-fix-apply ID=<fix id from the inbox>"; exit 2)
	@uv run python -m eulerlab.devtools.fixer $(ID)

# Questions nobody planned for, asked of every desk (ADR-267). Two to four requests each.
ask-eval:
	@uv run python -m eulerlab.assistant.ask_eval $(if $(ONLY),--only $(ONLY),) $(if $(PROVIDER),--provider $(PROVIDER),) $(if $(QUICK),--quick,) $(if $(DESKS),--desks,) $(if $(CORRECTIONS),--corrections,)

# The answers you marked wrong, and what you said was right (ADR-283).
corrections:
	@uv run python -m eulerlab.assistant.corrections

# How often the right record is among the first five found, Hindi and Hinglish included.
find-eval:
	@uv run python -m eulerlab.agents.find_eval

# Every agent's skill at its own job, scored by code (ADR-283). IMPROVE=1 also tries one better
# way of working for each, kept only if it scores higher on cases it never saw.
agent-skills:
	@uv run python -m eulerlab.agents.skills $(if $(ONLY),--only $(ONLY),) $(if $(IMPROVE),--improve,)

agent-eval:
	@uv run python -m eulerlab.agents.evaluate $(if $(ONLY),--only $(ONLY),)

relock:
	@test -n "$(DEPLOYMENT)" -a -n "$(NOTE)" || (echo "usage: make relock DEPLOYMENT=<id> NOTE='why the new code is accepted'"; exit 2)
	@uv run python -m eulerlab.deploy.version_lock $(DEPLOYMENT) --note "$(NOTE)"

# Once, after the ADR-219 move: relock deployments whose code only moved.
# Reports by default; APPLY=1 writes the locks (old hashes kept in history).
relock-moved:
	@uv run python tools/relock_moved.py $(if $(APPLY),--apply,)

gate-acceptance:
	@uv run python -m eulerlab.validation.gate_acceptance $(if $(SYMBOLS),--symbols $(SYMBOLS),)

gate:
	@uv run python -m eulerlab.gate_run $(if $(H),--hypothesis $(H),) $(if $(READ_HOLDOUT),--read-holdout $(READ_HOLDOUT),)

validate:
	@uv run python -m eulerlab.validation.run $(if $(H),--hypothesis $(H),)

# Approved strategies whose full test stopped before the gate: test them again (ADR-294).
gate-retry:
	@uv run python -m eulerlab.research.promote

test-engine:
	@uv run python -m eulerlab.backtest.selftest $(if $(UPDATE),--update-golden,)

backtest:
	@uv run python -m eulerlab.backtest.compare $(if $(ALLOW_LOW),--allow-low-grade,) $(if $(STRAT),--strategy $(STRAT),) $(if $(FEATURE),--feature $(FEATURE),) $(if $(REBALANCE),--rebalance $(REBALANCE),) $(if $(MIN_TURNOVER),--min-turnover $(MIN_TURNOVER),)

backtest-fast:
	@uv run python -m eulerlab.backtest.report $(if $(ALLOW_LOW),--allow-low-grade,) $(if $(STRAT),--strategy $(STRAT),) $(if $(FEATURE),--feature $(FEATURE),) $(if $(REBALANCE),--rebalance $(REBALANCE),) $(if $(MIN_TURNOVER),--min-turnover $(MIN_TURNOVER),) $(if $(COMPARE),--compare,)

ic:
	@uv run python -m eulerlab.features.tearsheet $(if $(FEATURE),--feature $(FEATURE),) $(if $(HORIZON),--horizon $(HORIZON),) $(if $(ALL),--all,)

build-panel:
	@uv run python -m eulerlab.features.build_panel $(if $(FROM),--from $(FROM),) $(if $(TO),--to $(TO),)

build-factors:
	uv run python -m eulerlab.corp_actions.build_factors $(if $(LIMIT_FILES),--limit-files $(LIMIT_FILES),) $(if $(OUT),--out $(OUT),)

# Weekly (jobs.py `factors-weekly`, T-4615): land this year's corporate actions
# again, rebuild both factor files, and swap them in only if every earlier row
# is unchanged. Added rows are new actions and are printed.
factors-weekly:
	uv run python -m eulerlab.corp_actions.feed --refresh
	uv run python -m eulerlab.ingest.filelock feed -- uv run python -m eulerlab.corp_actions.build_factors --guard --no-isin-master data/derived/instruments_no_isin.jsonl

# One-day moves beyond -40% / +67% that no factor explains (ADR-228), one
# bucket each, in data/derived/adjustment_audit.json. Reads the panel only.
adjust-audit:
	uv run python -m eulerlab.corp_actions.jump_audit $(if $(FACTORS),--price-factors $(FACTORS),)

# The stored corrected series beside the raw panel (ADR-228, T-4621): every
# known factor divided out as of today. For charts and checking, not signals.
adjusted-panel:
	uv run python -m eulerlab.corp_actions.adjusted_panel

# Pre-2011 panel rows have no ISIN; give them one through NSE's symbol-change
# list, or leave them out and count them (ADR-187). Writes OUT, never the panel.
legacy-isin:
	@test -n "$(STAGING)" -a -n "$(OUT)" || (echo "usage: make legacy-isin STAGING=rows.jsonl OUT=filled.jsonl"; exit 2)
	uv run python -m eulerlab.master.legacy_isin $(STAGING) $(OUT)

# One command to keep every dataset current, safe to schedule. Each step is
# idempotent: already-current data costs nothing, so re-running is cheap and
# a missed day self-heals on the next run.
# --reload-dir src: without it uvicorn polls every file under the repo,
# data/ included (64,323 files), four times a second for changed .py files:
# a whole CPU core, all day (measured 2026-10-27). src/ is 618 files.
api:
	uv run --extra web --extra angel uvicorn eulerlab.api.server:app --host 127.0.0.1 --port 8000 --reload --reload-dir src --timeout-graceful-shutdown 2

ui: $(STAMP)/web
	-@uv run python tools/render_metrics_handbook.py
	cd web && npm run dev

# Download and merge every backtest result from the bucket, whatever its size.
# The mirror after a batch skips files whose size matches; this does not.
results-pull:
	uv run python -m eulerlab.cloud_results

# Drop result rows that repeat another row in everything but the time written,
# here and in the bucket. Shows what it would do; APPLY=1 does it.
results-dedupe:
	@uv run python -m eulerlab.cloud_results --dedupe $(if $(APPLY),--apply,)

# The web code's own gates: types and the Next lint rules.
web-check:
	cd web && npm run typecheck && npm run lint && npm test

# The UI built once and served as built: what to run when using the app, not
# changing it. `make ui` compiles each screen on first visit and sends about
# 9 MB of script a page; the built one sends 0.2 MB (measured 2026-12-24).
# Built again only when a file under web/ changed. Its own folder, so `make ui`
# beside it cannot overwrite it.
WEB_SOURCES := $(shell find web/app web/components web/lib -type f 2>/dev/null) web/next.config.mjs web/tsconfig.json $(wildcard docs/METRICS/*.md docs/METRICS/*/*.md)
$(STAMP)/web-built: $(STAMP)/web $(WEB_SOURCES) $(if $(wildcard web/.next-app/BUILD_ID),,_always)
	@echo "building the screens, about a minute; only after they change"
	-@uv run python tools/render_metrics_handbook.py
	cd web && NEXT_DIST_DIR=.next-app npm run build
	@mkdir -p $(STAMP) && touch $@

ui-fast: $(STAMP)/web-built
	cd web && NEXT_DIST_DIR=.next-app npm run start

workbench: $(STAMP)/web-built
	@echo "starting the API on :8000 and the UI on :3000"
	@$(MAKE) -j2 api ui-fast

# While changing the screens: each edit shows at once, each page opens slower.
workbench-dev:
	@$(MAKE) -j2 api ui

acceptance:
	@uv run python tools/acceptance.py $(if $(ALL),--all,)

tweezer:
	@uv run python -m eulerlab.intraday.scan $(if $(UNIVERSE),--universe $(UNIVERSE),$(if $(SYMBOLS),,--universe nifty50)) $(if $(SYMBOLS),--symbols $(SYMBOLS),) $(if $(DAY),--day $(DAY),) $(if $(FROM),--from $(FROM),) $(if $(TO),--to $(TO),) $(if $(WORKERS),--workers $(WORKERS),) $(if $(QUIET),--quiet,) $(if $(PRUNE),--prune,)

# FII/DII provisional cash flows. NSE serves the latest day only, so this is
# capture-only: run it every trading evening (`make daily` does). ADR-098.
# REBUILD=1 rewrites data/derived/fii_dii_cash.jsonl from the landed files.
fii-dii:
	@uv run python -m eulerlab.ingest.fii_dii_cash $(if $(REBUILD),--rebuild,)

# Backfill FII/DII days NSE no longer serves, from Trendlyne, cross-checked
# against Groww and stockezee (ADR-099). One page per month, 2.5 s apart.
MONTHS ?= 12
fii-dii-history:
	@uv run python -m eulerlab.ingest.fii_dii_history --months $(MONTHS)

# India macro data (ADR-223, ADR-224, ADR-226). MoSPI's open API for CPI, IIP, WPI, GDP
# and RBI's monthly tables; PPAC for fuel demand; rbi.org.in for weekly forex, credit and M3, policy
# decisions, the meeting schedule and today's rates; OEA for the core-sector index; GSTN for GST
# collections; Grid-India for daily power demand. REBUILD=1 rewrites the stores from the landings.
india-macro:
	-uv run python -m eulerlab.ingest.mospi $(if $(REBUILD),--rebuild,)
	-uv run python -m eulerlab.ingest.rbi $(if $(REBUILD),--rebuild,)
	-uv run python -m eulerlab.ingest.ppac $(if $(REBUILD),--rebuild,)
	-uv run python -m eulerlab.ingest.oea $(if $(REBUILD),--rebuild,)
	-uv run python -m eulerlab.ingest.gstn $(if $(REBUILD),--rebuild,)
	-uv run python -m eulerlab.ingest.grid_india $(if $(REBUILD),--rebuild,)
	@uv run python -m eulerlab.india_macro.quality

# What the release calendar says is out and the store does not hold, and nothing
# else (ADR-259). Every half hour from launchd:
# `make schedule ACTION=install JOB=economy`. DRY=1 only says what is missing.
india-macro-due:
	@uv run python -m eulerlab.india_macro.on_time $(if $(DRY),--dry-run,)

# Every month and release not yet held: MoSPI from 2012, RBI from FROM (2012-01).
# Retries every 10 minutes until a pass has no failures (up to 8 passes);
# safe to stop and run again.
india-macro-backfill:
	@FROM=$(or $(FROM),2012-01) tools/india_macro_until_complete.sh

# Grid-India's daily power reports from FIRST (2013) to LAST, one financial year
# at a time, each year uploaded to B2 and deleted locally (~600 MB a year, ADR-226).
power-backfill:
	@FIRST=$(or $(FIRST),2013) $(if $(LAST),LAST=$(LAST),) tools/grid_india_backfill.sh

india-macro-check:
	@uv run python -m eulerlab.india_macro.quality

india-macro-signals:
	@uv run python -m eulerlab.india_macro.signals $(if $(AS_OF),--as-of $(AS_OF),)

# How much Nifty moves on each kind of release day, inside the research window
# (research 211). The Economy tab shows the result.
india-macro-study:
	@uv run python -m eulerlab.india_macro.study

ingest-nse-daily:
	@test -n "$(FROM)" || (echo "usage: make ingest-nse-daily FROM=2015-01-01 [TO=...]"; exit 2)
	uv run python -m eulerlab.ingest.nse_daily_files --from $(FROM) $(if $(TO),--to $(TO),)

market-history:
	uv run python -m eulerlab.market_history $(if $(SKIP_EXPIRIES),--skip-expiries,) $(if $(FULL),--full,)

session-studies:
	uv run python -m eulerlab.research.session_studies

# Research 072: Mukherjee & Mandal (2025) as written, then traded on the future.
gap-forecast:
	@uv run python -m eulerlab.research.gap_forecast_run

# Tonight's decision for the registered gap strategy, sent to Telegram. Run
# between 15:15 and 15:25 IST; needs a Kite token minted today. DRY=1 prints only.
gap-signal:
	@uv run python -m eulerlab.research.gap_signal $(if $(DRY),--dry-run,) $(if $(SCHEDULED),--scheduled,)

# Answer the operator's Telegram messages (status, positions, orders, next,
# signal, data, strategies, help). Read-only. The API runs this itself; use
# this target when the workbench is not running.
telegram-bot:
	@uv run python -m eulerlab.telegram_bot

rebuild-ohlc:
	uv run python -m eulerlab.features.rebuild_ohlc $(if $(SWAP),--swap,)

# ADR-106: how alike are the stored daily strategies? Reads stored reports only; spends no trial.
strategy-map:
	@uv run python -m eulerlab.research.strategy_map

india-papers:
	@uv run --extra web python -m eulerlab.research.run_india $(if $(ONLY),--only $(ONLY),)

# The stock screener (ADR-136): point-in-time annual fundamentals, the six models'
# backtests (screening runs, no trial spent), and today's lists.
# fundamental_live (ADR-220): NSE XBRL fundamentals for MarketMatrix, five years,
# filings only. Fetch is resumable (about 20 h for every company the first time).
fundamental-live-fetch:
	@uv run python -m eulerlab.ingest.filelock fundamental_live -- uv run python -u -m eulerlab.fundamental_live fetch $(if $(LIMIT),--limit $(LIMIT),) $(if $(SYMBOLS),--symbols $(SYMBOLS),)

fundamental-live-build:
	@uv run python -m eulerlab.fundamental_live build $(if $(SYMBOLS),--symbols $(SYMBOLS),)

fundamental-live-api:
	uv run --extra web python -m eulerlab.fundamental_live serve

fundamentals-annual:
	@uv run python -m eulerlab.screener build-fundamentals

screener-models:
	@uv run --extra web python -m eulerlab.research.run_india --set screener $(if $(ONLY),--only $(ONLY),)

screener:
	@uv run python -m eulerlab.screener build

stock-research:
	@uv run python -m eulerlab.research.stock_research $(if $(REFIT),--refit,)

# Which stocks move 10%+ tomorrow (research 236, ADR-229): walk-forward report on
# 2017-2023 and tonight's ranked up and down lists, data/derived/big_movers.json.
# SELECTION=1 scores 2024-2025 once, with the spec frozen. About 30 minutes.
big-movers:
	@uv run --extra research-ml python -m eulerlab.research.big_movers $(if $(SELECTION),--selection,)

stock-research-fit:
	@uv run python -m eulerlab.research.stock_research --fit-only $(if $(REFIT),--refit,)

# Research 229: linear vs stock-only ML vs top-down ML, 20-session swing, recorded once each (ADR-227).
topdown-ml:
	@uv run --extra research-ml python -m eulerlab.research.topdown_ml $(if $(TOP),--top $(TOP),) $(if $(SKIP),--skip $(SKIP),)

# Research 182: the six top-down screeners and the lists they must beat (halves, 2x costs, by year).
topdown-screen:
	@uv run --extra web python -m eulerlab.research.topdown_run $(if $(ONLY),--only $(ONLY),)

# Research 113: five daily rules from GitHub repositories, on the same engine and window.
github-daily:
	@uv run --extra web python -m eulerlab.research.run_india --set github $(if $(ONLY),--only $(ONLY),)

# Research 113 batch 3: momentum and reversal refinements with published evidence.
evidence-daily:
	@uv run --extra web python -m eulerlab.research.run_india --set evidence $(if $(ONLY),--only $(ONLY),)

# Research 113 batch 5: earnings-event strategies, on the announcement data's window.
events-daily:
	@uv run --extra web python -m eulerlab.research.run_india --set events $(if $(ONLY),--only $(ONLY),)

# Sweep volatility-adjusted momentum's window, names held and rebalance; choose
# on 2016-2023, test once on 2024 on. Resumable. Research 067.
tune-sharpe-momentum:
	@uv run python -m eulerlab.research.tune_sharpe_momentum $(if $(ANALYSE),--analyse-only,)

tweezer-report:
	@uv run python -m eulerlab.intraday.tweezer_report $(if $(HOLD),--hold $(HOLD),--hold 1,5,20) $(if $(FROM),--from $(FROM),) $(if $(TO),--to $(TO),)

montecarlo:
	@uv run python -m eulerlab.validation.montecarlo_run $(if $(FEATURE),--feature $(FEATURE),) $(if $(DAYS),--days $(DAYS),) $(if $(SIMS),--simulations $(SIMS),)

chaos:
	@uv run python -m eulerlab.oms.chaos

# --- Live-price paper, readiness, lessons, guardian, feedback (ADR-152, ADR-153) ---
live-shadow-plan:
	@uv run --extra angel python -m eulerlab.deploy.live_shadow plan

live-shadow-open:
	@uv run --extra angel python -m eulerlab.deploy.live_shadow open

live-shadow-close:
	@uv run --extra angel python -m eulerlab.deploy.live_shadow close

live-shadow-evening:
	-@uv run --extra angel python -m eulerlab.deploy.live_shadow reconcile
	@uv run --extra angel python -m eulerlab.deploy.live_shadow plan

live-shadow-summary:
	@uv run --extra angel python -m eulerlab.deploy.live_shadow summary

angel-readonly:
	@uv run --extra angel python -m eulerlab.broker.angel_check readonly $(if $(SYMBOL),--symbol $(SYMBOL),)

angel-proof:
	@uv run --extra angel python -m eulerlab.broker.angel_check proof --symbol "$(SYMBOL)" --confirm "$(CONFIRM)"

readiness:
	@uv run python -m eulerlab.deploy.readiness $(if $(STRATEGY),--strategy $(STRATEGY),)

lessons-seed:
	@uv run python -m eulerlab.agents.lessons seed

lessons:
	@uv run python -m eulerlab.agents.lessons show $(if $(AGENT),--agent $(AGENT),)

feedback:
	@uv run python -m eulerlab.agents.feedback "$(TEXT)"

guardian:
	@uv run python -m eulerlab.agents.guardian status

agents-resume:
	@test -n "$(REASON)" || (echo 'usage: make agents-resume REASON="why it is safe to resume"'; exit 2)
	@uv run python -m eulerlab.agents.guardian clear --reason "$(REASON)"

# Hourly (job halt-watch, ADR-217): Telegram again at 2 h and 8 h while a halt is on.
agents-halt-watch:
	@uv run python -m eulerlab.agents.guardian escalate

# --- running on a server (ADR-164) ------------------------------------------------
# The same fourteen jobs launchd runs on the Mac, as one process that catches up
# after a restart. `make health` is the one page that says whether it is all alive.
scheduler:
	@uv run --extra web --extra angel python -m eulerlab.scheduler

scheduler-list:
	@uv run python -m eulerlab.scheduler --list

scheduler-tick:
	@uv run --extra web --extra angel python -m eulerlab.scheduler --tick

# The trading process: runs the live book, only when a session is armed on the Live
# tab. Keep it running through the day; the workbench can restart without it.
# The dead-man switch runs beside it, in its own process: it must outlive a crash here.
live-trader:
	@$(MAKE) --no-print-directory -j2 live-trader-alone deadman

live-trader-alone:
	@uv run --extra angel python -m eulerlab.deploy.live_trader

# The dead-man switch: in the kill-switch process, trips the switch when the live
# book's clock goes quiet in market hours. Needs no broker credential.
deadman:
	@uv run python -m eulerlab.oms.deadman

health:
	@uv run python -m eulerlab.health

# Before a trading session: health plus B2, a live quote, the price panel,
# the next session's live-price plan and the kill switch. Sends nothing.
preopen-check:
	@uv run python -m eulerlab.health --preopen

# The autonomy scorecard (ADR-173): spend, search, gate use and paper books,
# from stored records only. Runs no test and asks no model.
scorecard:
	@uv run python -m eulerlab.scorecard

# Postgres (ADR-165), only when EULERLAB_DATABASE_URL is set. Order on a new
# install: db-migrate, db-import, then set the variable for every process.
db-migrate:
	@uv run --extra db python -m eulerlab.db

db-import:
	@uv run --extra db python -m eulerlab.db.importer

# The database as files under db_export/ (the nightly agents-backup does this
# first, then sends them to B2). db-restore loads them into an EMPTY database,
# after `make agents-restore` has fetched them.
db-export:
	@uv run --extra db python -m eulerlab.db.export

db-restore:
	@uv run --extra db python -m eulerlab.db.export --restore

# Accounts (ADR-168), for a server with EULERLAB_AUTH=on. Examples:
#   make account ARGS="workspace Alpha"
#   make account ARGS="user you@example.com alpha owner"     (asks for a password)
#   make account ARGS="token you@example.com alpha laptop"   (prints the token once)
account:
	@uv run --extra db python -m eulerlab.accounts $(ARGS)

# Delta crypto by hand (ADR-265). The check is pretend money on the demo account; the
# stop cancels every order and closes every position, on the real one unless told.
.PHONY: delta-demo-check delta-stop
delta-demo-check:
	@uv run python -m eulerlab.manual.account_check

delta-stop:
	@uv run python -m eulerlab.deploy.delta_stop --account $(or $(ACCOUNT),real)

# The Indian brokers by hand (ADR-281). The check only reads. The stop cancels every
# order that could open something and closes same-day trades; it never sells holdings.
.PHONY: broker-check broker-stop
broker-check:
	@uv run python -m eulerlab.manual.broker_check --broker $(or $(BROKER),dhan)

broker-stop:
	@uv run python -m eulerlab.deploy.broker_stop --broker $(or $(BROKER),all)
# What real option structures wait for (ADR-282). It only reads.
.PHONY: dhan-options-check
dhan-options-check:
	@uv run python -m eulerlab.structures.check

kill-status:
	@uv run python -m eulerlab.oms.killswitch

kill-stop:
	@test -n "$(REASON)" || (echo 'usage: make kill-stop REASON="why"'; exit 2)
	@uv run python -m eulerlab.oms.killswitch --trip "$(REASON)"

# Every Nifty option and future from the daily F&O bhavcopy, one line per day.
# Resumable. Research 070.
nifty-options:
	@uv run python -m eulerlab.options.nifty_history $(if $(FROM),--from $(FROM),)

# Research 070's two strategies on the Nifty options history.
options-strategies:
	@uv run python -m eulerlab.options.run_strategies

# Research 071's two intraday papers on NIFTYBEES minute bars.
intraday-papers:
	@uv run python -m eulerlab.intraday.session_papers_run $(if $(SYMBOL),--symbol $(SYMBOL),)

# Research 076: five intraday rules from Indian sources. NIFTYBEES for the
# three index rules, the 100 largest stocks for the other two. About 15 minutes;
# INDEX_ONLY=1 runs the index rules alone in seconds.
india-intraday:
	@uv run python -m eulerlab.intraday.india_papers_run $(if $(INDEX_ONLY),--index-only,) $(if $(STOCKS),--stocks $(STOCKS),)

# Research 078: two stock rules from US papers (end-of-day reversal, the
# opening half-hour repeating) on the 100 largest stocks. About 4 minutes.
stock-intraday:
	@uv run python -m eulerlab.intraday.stock_papers_run $(if $(STOCKS),--stocks $(STOCKS),)

# Research 087: price-only tests of three non-duplicate Indian stock ideas.
stock-intraday-candidates:
	@uv run python -m eulerlab.strategies.studies.stock_candidate

# Research 088: public company/GitHub candidates screened on the fixed NSE
# minute universe. Volume-profile results are HLC3-weighted OHLCV proxies.
company-github-intraday:
	@uv run python -m eulerlab.strategies.studies.company_github

# Research 089: additional GitHub strategy screen; one new price-data rule.
github-followup-intraday:
	@uv run python -m eulerlab.strategies.studies.github_followup

# Research 090: GitHub surge/pullback continuation, using frozen code defaults.
github-momentum-pullback-intraday:
	@uv run python -m eulerlab.strategies.studies.github_momentum_pullback

# Research 093: 5-minute inside-bar breakout on fixed NSE stocks.
inside-bar-intraday:
	@uv run python -m eulerlab.strategies.studies.inside_bar

# Research 094: source-defined Hikkake false-breakout pattern on NSE minutes.
hikkake-intraday:
	@uv run python -m eulerlab.strategies.studies.hikkake

# Research 095: price-only 5/15 EMA crossover adaptation from a GitHub repo.
github-ema-crossover-intraday:
	@uv run python -m eulerlab.strategies.studies.github_ema_crossover

# Research 096: hourly trend-aligned 15-minute Supertrend re-entry.
supertrend-alignment-intraday:
	@uv run python -m eulerlab.strategies.studies.supertrend_alignment

# Research 097: lagged NSE participant-wise FII index-futures positioning.
fii-positioning-intraday:
	@uv run python -m eulerlab.strategies.studies.fii_participant_oi

# Research 103: cost-aware 30-minute Random Forest signal adapted to NSE stocks.
cost-aware-ml-intraday:
	@uv run --extra research-ml python -m eulerlab.strategies.studies.cost_aware_ml

# Research 106: simple GitHub Keltner Channel close breakout.
github-keltner-intraday:
	@uv run python -m eulerlab.strategies.studies.github_keltner

# Research 107: simple GitHub Turtle/Donchian 5-minute channel breakout.
github-donchian-intraday:
	@uv run python -m eulerlab.strategies.studies.github_donchian

# Research 108: simple GitHub prior-day pivot breakout.
github-pivot-intraday:
	@uv run python -m eulerlab.strategies.studies.github_pivot_breakout

# Research 109: GitHub engulfing + volume + RSI screen, adapted to NSE.
github-engulfing-intraday:
	@uv run python -m eulerlab.strategies.studies.github_engulfing

# Research 110: GitHub 3-bar ATR momentum burst with volume confirmation.
github-momentum-burst-intraday:
	@uv run python -m eulerlab.strategies.studies.github_momentum_burst

# Research 111: GitHub Connors RSI(2) pullback with SMA trend and exit.
github-rsi2-intraday:
	@uv run python -m eulerlab.strategies.studies.github_rsi2_pullback

# Research 112: five Indian intraday rules over every F&O stock, one pass (~15 min).
india-five-intraday:
	@uv run python -m eulerlab.strategies.studies.india_five

# Research 153 (H-0040): fade the results-morning gap, from the india-five cache.
results-gap-fade:
	@uv run python -m eulerlab.strategies.studies.results_gap_fade

# Research 153 (H-0041): sell the Nifty straddle at the open on expiry day.
expiry-straddle:
	@uv run python -m eulerlab.options.expiry_straddle_screen

# Research 166: four Nifty/BankNifty futures rules on 15-minute bars, and four
# index-option expiry-day straddles (H-0041, H-0103 to H-0105). No trial spent.
index-futures:
	@uv run python -m eulerlab.strategies.studies.index_futures

index-expiry:
	@uv run python -m eulerlab.options.index_expiry_screen

# Stored reports for gated stock strategies, so the library shows them (no trial).
# H="H-0175 H-0196" for chosen cards; FROM=<results.jsonl> for every card a rebacktest scored (ADR-199).
library-reports:
	@uv run python -m eulerlab.research.library_reports $(if $(H),--only $(H),) $(if $(FROM),--from-results $(FROM),)

# Research 178: ten rules on signals the rule engine lacks (H-0184 to H-0193).
new-signals:
	@uv run python -m eulerlab.strategies.studies.new_signals

# Research 176: ten more rules on every liquid NSE stock, daily bars (H-0164 to H-0173).
daily-more:
	@uv run python -m eulerlab.strategies.studies.daily_more

# Research 174: which stocks were trade-for-trade each day, from the cash bhavcopies.
trade-for-trade:
	@uv run python -m eulerlab.ingest.trade_for_trade

# Research 173: research 172's PROMOTEs on every liquid NSE stock, daily bars (H-0161, H-0162).
daily-universe:
	@uv run python -m eulerlab.strategies.studies.daily_universe $(ARGS)

# Research 172: five swing and five intraday rules on non-price data (H-0151 to H-0160).
other-data-screen:
	@uv run python -m eulerlab.strategies.studies.other_data

# Research 171: ten stock day trades at 1x (H-0141 to H-0150).
onex-screen:
	@uv run python -m eulerlab.strategies.studies.onex

# Research 170: ten paper-backed, market-neutral stock day trades (H-0131 to H-0140).
quant-screen:
	@uv run python -m eulerlab.strategies.studies.quant

# Research 168: ten MFT-style stock scalps on 5-minute closes at Zerodha MIS size (H-0111 to H-0120).
mft-screen:
	@uv run python -m eulerlab.strategies.studies.mft

# Research 167: four stock fades after NSE clarification queries (H-0107 to H-0110).
nse-queries:
	@uv run python -m eulerlab.strategies.studies.nse_query

# Research 154: how far stocks move in minutes, against a round trip's cost.
move-cost-map:
	@uv run python -m eulerlab.intraday.move_cost_map

# Research 154 (H-0042, H-0043): two minute-level scalps on F&O stocks.
minute-scalps:
	@uv run python -m eulerlab.strategies.studies.minute_scalp

# Research 155 (H-0045 to H-0049): five minute-level cash rules at 1x.
cash-five:
	@uv run python -m eulerlab.strategies.studies.cash_five

# Research 155 (H-0050): the in-play ORB with fewer trades, chosen on 2021-2023, tested on 2024.
in-play-variants:
	@uv run python -m eulerlab.intraday.in_play_variants

# Research 156 (H-0051 to H-0055): drift bursts and calendar days, cash, 1x.
cash-events:
	@uv run python -m eulerlab.strategies.studies.cash_events

# Research 157 (H-0056 to H-0060): intraday persistence, volume and attention, cash, 1x.
cash-volume:
	@uv run python -m eulerlab.strategies.studies.cash_volume

# Research 158 (H-0061 to H-0065): option-signal, half-hour and overnight-winner cash rules, 1x.
option-signals:
	@uv run python -m eulerlab.strategies.studies.option_signal

# Research 159 (H-0066 to H-0070): overnight-daytime tug-of-war cash rules, 1x.
tug-of-war:
	@uv run python -m eulerlab.strategies.studies.tug_of_war $(if $(DAILY),--daily,)

# Research 160 (H-0072 to H-0076): intraday news rules from NSE corporate announcements.
news-intraday:
	@uv run python -m eulerlab.strategies.studies.news

# Research 161 (H-0077 to H-0082): laggards, intraday pairs, ex-dates, VWAP stretch, 1x.
minute-six:
	@uv run python -m eulerlab.strategies.studies.minute_six

# Research 162 (H-0083 to H-0087): beta, MAX, illiquid last half-hour, pinning, OI build-up. Needs `make minute-six` first.
stock-fo:
	@uv run python -m eulerlab.strategies.studies.stock_fo

# Research 163 (H-0088 to H-0092): skew, call-put IV, IV changes, put-call volume, RV minus IV. Needs `make minute-six` first.
option-iv:
	@uv run python -m eulerlab.strategies.studies.option_iv

# Research 164 (H-0093 to H-0097): bulk deals, SAST promoter buying, F&O ban entry, SLBM borrowing. Needs `make minute-six` and the reports backfilled from 2021-07-01.
nse-reports-intraday:
	@uv run python -m eulerlab.strategies.studies.nse_reports

# ADR-143: the gate's PROMOTE and PAPER strategies from 2016 to the holdout end. READS THE HOLDOUT.
full-history:
	@test -n "$(READ_HOLDOUT)" || (echo "usage: make full-history READ_HOLDOUT=<operator>  (records a holdout read per strategy)"; exit 2)
	@uv run python -m eulerlab.research.full_history --read-holdout "$(READ_HOLDOUT)"

# Five paper-driven microstructure rules: inspect the required data and save a
# readiness report before spending any strategy trials.
microstructure-five:
	@uv run python -m eulerlab.intraday.microstructure_five --output docs/RESEARCH/133-microstructure-five-readiness.json

# FYERS' official individual-app login and approved expired-F&O history path.
fyers-auth:
	@uv run python -m eulerlab.ingest.fyers_expired_fo auth

fyers-expired-fo:
	@uv run python -m eulerlab.ingest.fyers_expired_fo fetch --underlying "$(UNDERLYING)" --from "$(FROM)" --to "$(TO)"

# One fixed single-stock-future lead/cash evaluation; no parameter search.
microstructure-five-futures:
	@uv run python -m eulerlab.intraday.futures_cash_backtest --underlying "$(or $(UNDERLYING),NSE:RELIANCE-EQ)" --cash-symbol "$(or $(CASH_SYMBOL),RELIANCE)" --from "$(or $(FROM),2026-03-01)" --evaluation-from "$(or $(EVAL_FROM),2026-06-01)" --to "$(or $(TO),2026-08-03)"

# Retry both mirrors without another FYERS login or market-data request.
microstructure-five-b2:
	@uv run python -m eulerlab.ingest.sync_cloud --only fyers_expired_fo --verify
	@uv run python -m eulerlab.ingest.sync_derived --root data/derived/microstructure_five/micro-05 --verify

# NSE results-filing timestamps: lands each finished quarter once, then derives.
nse-earnings-announcements:
	@uv run python -m eulerlab.ingest.nse_earnings_announcements

# Research 084: fixed Gold ETF moving-average and Indian stock reversal screens.
gold-stock-intraday-screen:
	@uv run --extra research-ml python -m eulerlab.strategies.studies.research

gold-stock-intraday-optimize:
	@uv run --extra research-ml python -m eulerlab.intraday.strategy_optimizer

# Copy each research study's stored results into the strategy library. Safe
# to run again; run it after any of the four study targets.
library-sync:
	@uv run python -m eulerlab.research.library_sync

# Every active paper deployment, replayed to the latest close: catches up
# missed days, sends nothing twice, halts on a broken book. ADR-060.
# What the Instruments "Update all data" button runs, from a terminal: fetch
# only what is missing, rebuild every table and the paper books, mirror what
# the cloud lacks. Refused while `make daily` holds the feed lock.
feed:
	@uv run python -m eulerlab.ingest.daily_feed

coverage:
	@uv run python -m eulerlab.ingest.coverage

paper-daily:
	@uv run python -m eulerlab.deploy.runner $(if $(ONLY),--only $(ONLY),)

paper:
	@uv run python -m eulerlab.paper.runner $(if $(FEATURE),--feature $(FEATURE),) $(if $(DAYS),--days $(DAYS),) $(if $(SLIPPAGE),--slippage-bps $(SLIPPAGE),) $(if $(TOP_N),--top-n $(TOP_N),) $(if $(RESET),--reset,)

attribution:
	@uv run python -m eulerlab.paper.attribution $(if $(FEATURE),--feature $(FEATURE),) $(if $(DAYS),--days $(DAYS),) $(if $(SLIPPAGE),--slippage-bps $(SLIPPAGE),) $(if $(FRICTIONLESS),--frictionless,)

reconcile-book:
	@uv run python -m eulerlab.oms.book

# Is the Kite token from today, or from a day the market has since moved past?
#
# The token expires at 6 AM and reminting it needs an interactive login, so an
# unattended job cannot renew it. Checking first turns "the minute ingest
# silently did nothing" into a line in the log that names the cause — which is
# the difference between noticing on the day and noticing in a month.
kite-fresh:
	@uv run python -c "from eulerlab.broker.kite_session import check_fresh; raise SystemExit(check_fresh())"

# Minute bars for the last few sessions. NOT a backfill: --years 5 is a one-off
# of ~13,500 chunks, this keeps the tail current.
# Without a fresh Kite token, Angel One SmartAPI fills the sessions Kite missed
# (daily_feed.angel_minute_fill, 2026-11-09), so the minute bars need no login.
daily-minute:
	@if $(MAKE) --no-print-directory kite-fresh >/dev/null 2>&1; then \
	  uv run python -m eulerlab.ingest.backfill_minute --years 1 $(if $(LIMIT),--limit $(LIMIT),); \
	else \
	  uv run --extra angel python -c "from eulerlab.ingest.daily_feed import angel_minute_fill; print(angel_minute_fill())"; \
	  $(MAKE) --no-print-directory upload-verified TREES="kite_index_minute"; \
	fi

# Five-year MCX iCOMDEX minute history; the manifest makes repeats incremental.
# NSE daily reports: bulk/block deals, short selling, F&O ban, SLBM, MTF,
# insider (PIT) and SAST filings, plus today's pledge, IPO and Nifty 50 list
# snapshots. Research 130, ADR-095. FROM defaults to a week back.
nse-reports:
	-uv run python -m eulerlab.ingest.nse_reports --from $(if $(FROM),$(FROM),$$(date -v-7d +%Y-%m-%d))
	-@$(MAKE) --no-print-directory market-reports
	@$(MAKE) --no-print-directory upload-verified TREES="nse_reports"

# Dashboard → India → Deals & filings, from the landed reports (ADR-096).
# Runs inside nse-reports, before the upload deletes the local copies.
market-reports:
	uv run python -m eulerlab.market_reports

# Kite 1-minute candles for NIFTY 50, NIFTY BANK and INDIA VIX. YEARS=1 default.
index-minute:
	@$(MAKE) --no-print-directory kite-fresh && uv run python -m eulerlab.ingest.kite_index_minute $(if $(YEARS),--years $(YEARS),)
	@$(MAKE) --no-print-directory upload-verified TREES="kite_index_minute"

# Kite five-level depth for the Nifty 50, the index and the near future, until
# 15:31 IST. depth-day records, then uploads and deletes after verification.
depth-record:
	@$(MAKE) --no-print-directory kite-fresh && uv run python -m eulerlab.ingest.depth_recorder $(if $(RUN_SECONDS),--seconds $(RUN_SECONDS),)

# NSE option-chain snapshot (bids and asks exist only in market hours).
# Scheduled at 10:05, 12:05, 14:05, 15:05 IST; exits at once outside a session.
option-chain:
	@uv run python -m eulerlab.ingest.nse_chain --market-hours

depth-day:
	-@$(MAKE) --no-print-directory depth-record
	@$(MAKE) --no-print-directory upload-verified TREES="kite_depth"

# Upload trees to B2 and delete a local file only when the bucket's size and
# SHA-256 match it. KEEP=1 verifies without deleting.
upload-verified:
	@uv run python -m eulerlab.ingest.verified_prune $(TREES) $(if $(KEEP),--keep,)

# Angel One minute bars for sessions Kite missed (no browser login), e.g. Muhurat:
# make angel-minute FROM=2026-11-08. Lands in Kite's stores (kite_minute, kite_index_minute),
# in Kite's format, marked source angel_one (ADR-157, 2026-11-09). ARGS=--migrate copies the
# first fills from data/landing/angel_minute once.
angel-minute:
	uv run --extra angel python -m eulerlab.ingest.angel_minute $(if $(FROM),--from $(FROM) --to $(if $(TO),$(TO),$(FROM)),) $(ARGS)

# Angel minute history before Kite's five years (from 3 Oct 2016), plus the
# delisted names in config/angel_delisted_tokens.csv, into
# data/landing/angel_minute_history. Newest month first; resumable. Research 193.
# FROM=2018-11-01 default: the operator's 8 years (2026-11-14, "leave Oct 2016 to Oct 2018"); Angel goes back to 2016-10-03.
angel-history:
	uv run --extra angel python -m eulerlab.ingest.angel_minute --history --from $(if $(FROM),$(FROM),2018-11-01) $(if $(TO),--to $(TO),) $(ARGS)

# Kite/Angel factor per symbol over 20 Aug to 15 Sep 2021, with drift and seam
# checks (ADR-185). Needs `make angel-history FROM=2021-08-19 TO=2021-09-15` first.
angel-rescale:
	uv run python -m eulerlab.ingest.angel_rescale $(if $(LIMIT),--limit $(LIMIT),)

# Run the Angel history backfill under launchd until it is complete: restarted
# five minutes after any non-zero exit (rate limit, login, killed process), with
# B2 upload-and-delete every 30 minutes. ACTION=install|uninstall|status.
ANGEL_PLIST := $(HOME)/Library/LaunchAgents/com.eulerlab.angel-backfill.plist
angel-backfill-supervise:
	@case "$(if $(ACTION),$(ACTION),status)" in \
	install) mkdir -p data/logs "$(HOME)/Library/LaunchAgents"; \
	  sed -e "s#@REPO@#$(CURDIR)#g" -e "s#@HOME@#$(HOME)#g" tools/com.eulerlab.angel-backfill.plist > "$(ANGEL_PLIST)"; \
	  launchctl unload "$(ANGEL_PLIST)" 2>/dev/null; launchctl load -w "$(ANGEL_PLIST)"; \
	  echo "loaded $(ANGEL_PLIST); log data/logs/angel_backfill.log";; \
	uninstall) launchctl unload -w "$(ANGEL_PLIST)" 2>/dev/null; rm -f "$(ANGEL_PLIST)"; echo "removed";; \
	*) launchctl list | grep com.eulerlab.angel-backfill || echo "not loaded";; \
	esac

mcx-index-minute:
	@$(MAKE) --no-print-directory kite-fresh && uv run python -m eulerlab.ingest.kite_mcx_indices --years 5

# Available minute history for the current standard MCX Gold contract only.
# Kite's continuous API returns expired-futures candles at daily frequency.
mcx-gold-minute:
	@$(MAKE) --no-print-directory kite-fresh && uv run python -m eulerlab.ingest.kite_mcx_gold --years 5
	@$(MAKE) --no-print-directory upload-tree TREES="mcx_gold"

mcx-gold-backtest:
	@uv run python -m eulerlab.intraday.mcx_gold_backtest

# Angel One's active MCX Gold token supplies the rolled front-month minute series.
angel-mcx-gold-minute:
	@uv run --extra angel -m eulerlab.ingest.angel_mcx_gold $(if $(YEARS),--years $(YEARS),)
	@$(MAKE) --no-print-directory upload-tree TREES="angel_mcx_gold"

# The Indian data from 15:31 IST, retried every 10 minutes until the bhavcopy
# and minute bars are in (or 21:00); minute bars stand in meanwhile. ADR-079.
# Scheduled by `make schedule ACTION=install JOB=india-live`. ONCE=1: one pass.
india-live:
	@uv run python -m eulerlab.ingest.india_live $(if $(ONCE),--once,)

# `daily` holds the `feed` lock for the whole run, the lock the Instruments
# button takes too, so the overnight job and a click cannot both append the
# same day (T-4032). If the other holds it, this exits 75 and says who.
daily:
	@uv run python -m eulerlab.ingest.filelock feed -- $(MAKE) --no-print-directory daily-run

daily-run:
	@# One dataset at a time: download it, upload its folder to B2, delete the
	@# local copy, then the next (`upload-tree ... DELETE=1`). A file is deleted
	@# only when a fresh listing shows it in the bucket at the same size, so a
	@# failed upload keeps its file. Two folders are deleted a little later
	@# than they are uploaded, because a build right after reads them: the NSE
	@# files (market history, price panel, Nifty options, paper books) and the
	@# US files (US panel). Until 2026-10-13 everything was downloaded first
	@# and uploaded once at the end, behind fundamentals.
	@echo "== EOD bhavcopy (weekends too: Muhurat and other special sessions, ADR-157) =="
	-uv run python -m eulerlab.ingest.nse_eod --from $$(date -v-7d +%Y-%m-%d) --include-weekends
	-@$(MAKE) --no-print-directory upload-tree TREES="nse"
	@echo "== participant OI =="
	-uv run python -m eulerlab.ingest.backfill_oi --from $$(date -v-7d +%Y-%m-%d)
	@echo "== NSE reports (deals, ban list, SLBM, MTF, insider, SAST, snapshots) =="
	-$(MAKE) --no-print-directory nse-reports
	@echo "== NSE index closes (incl. India VIX) and delivery =="
	-uv run python -m eulerlab.ingest.nse_daily_files --from $$(date -v-7d +%Y-%m-%d)
	-@$(MAKE) --no-print-directory upload-tree TREES="nse"
	@echo "== FII/DII cash flows (NSE serves today only) =="
	-uv run python -m eulerlab.ingest.fii_dii_cash
	-@$(MAKE) --no-print-directory upload-tree TREES="fii_dii" DELETE=1
	@echo "== India macro: MoSPI CPI/IIP/WPI, RBI weekly data and rates (ADR-223, ADR-224) =="
	-$(MAKE) --no-print-directory india-macro
	-@$(MAKE) --no-print-directory upload-tree TREES="mospi rbi ppac oea gstn grid_india" DELETE=1
	-uv run python -m eulerlab.market_history --skip-expiries
	@# The panel and the paper books come straight after the bhavcopy, from the
	@# local landed file, so a slow or failed network step below cannot leave
	@# them a day behind (2026-10-08, RUNBOOKS/paper-books-behind.md).
	@echo "== price panel =="
	-$(MAKE) --no-print-directory build-panel
	@echo "== fair value by industry (every two weeks) =="
	-$(MAKE) --no-print-directory fair-value-market DUE=1
	@echo "== Nifty options (last 30 days, only days not stored) =="
	-$(MAKE) --no-print-directory nifty-options FROM=$$(date -v-30d +%Y-%m-%d)
	@# Before the paper books: H-0052 trades the session before a holiday.
	@echo "== NSE holidays =="
	-uv run python -m eulerlab.ingest.holidays
	@echo "== paper deployments (bring each up to the latest close) =="
	-$(MAKE) --no-print-directory paper-daily
	@# The builds above have read today's NSE files; the local copies can go.
	-@$(MAKE) --no-print-directory upload-tree TREES="nse" DELETE=1
	@echo "== mutual fund NAVs =="
	-uv run python -m eulerlab.ingest.mf_backfill --snapshot-only
	-@$(MAKE) --no-print-directory upload-tree TREES="mf" DELETE=1
	@echo "== economic calendar =="
	-uv run python -m eulerlab.ingest.forexfactory
	-@$(MAKE) --no-print-directory upload-tree TREES="calendar" DELETE=1
	@echo "== board meetings, then the after-close note (now the day's closes, flows and calendar are in) =="
	-uv run python -m eulerlab.ingest.board_meetings
	-uv run python -m eulerlab.agents.runtime market_brief --arg mode=after-close
	@echo "== minute bars (needs a token minted today) =="
	-$(MAKE) --no-print-directory daily-minute
	@echo "== provisional daily bars (minute bars while the bhavcopy is missing) =="
	-uv run python -m eulerlab.ingest.provisional_daily
	-@$(MAKE) --no-print-directory upload-tree TREES="kite_minute" DELETE=1
	@echo "== index minute bars: NIFTY 50, NIFTY BANK, INDIA VIX (needs a token minted today) =="
	-$(MAKE) --no-print-directory index-minute
	@echo "== MCX iCOMDEX minute bars (needs a token minted today) =="
	-$(MAKE) --no-print-directory mcx-index-minute
	-@$(MAKE) --no-print-directory upload-tree TREES="mcx_indices" DELETE=1
	@# Crypto is off by default since 2026-11-14, by the operator's word: it
	@# rewrote the tracked config/universe_crypto.txt mid-run and broke a push
	@# hook. `make daily CRYPTO=1` runs it.
	@$(if $(CRYPTO),echo "== crypto (Binance public archive, no auth) ==",echo "== crypto: skipped (CRYPTO=1 runs it) ==")
	-$(if $(CRYPTO),uv run python -m eulerlab.ingest.crypto_backfill --years 1,)
	-$(if $(CRYPTO),uv run python -m eulerlab.ingest.crypto_fill,)
	-@$(if $(CRYPTO),$(MAKE) --no-print-directory upload-tree TREES="crypto" DELETE=1,)
	@echo "== FX (FXCM weekly candles) =="
	-uv run python -m eulerlab.ingest.fx_bulk_backfill --from-year $$(date +%Y)
	-@$(MAKE) --no-print-directory upload-tree TREES="fx" DELETE=1
	@echo "== market-wide news and its tone (uploaded with the news below) =="
	-uv run python -m eulerlab.ingest.market_news
	@echo "== per-instrument news (equity, crypto, FX) =="
	-uv run python -m eulerlab.ingest.news
	-@$(MAKE) --no-print-directory upload-tree TREES="news names" DELETE=1
	@echo "== index levels, movers, sectors =="
	-uv run python -m eulerlab.indices
	-@$(MAKE) --no-print-directory upload-tree TREES="marketdata" DELETE=1
	@echo "== US bars, actions, news =="
	@# From the first of last month, not 2016. Re-fetching ten years every
	@# night rewrote ~37,000 files and the upload after it ran for hours and
	@# never finished (HISTORY #68). The history is in B2; `make us-bars
	@# FROM=2016-01-01` refills it on demand.
	-uv run python -c "from eulerlab.ingest import alpaca; s=alpaca.sp500_symbols(); alpaca.land_bars([*s, 'SPY'], start='$$(date -v-1m +%Y-%m-01)'); alpaca.land_actions(s, start='$$(date -v-1m +%Y-%m-01)'); alpaca.land_news(s, start='2026-06-01')"
	-@$(MAKE) --no-print-directory upload-tree TREES="us"
	@echo "== US panel =="
	-$(MAKE) --no-print-directory build-us-panel
	-@$(MAKE) --no-print-directory upload-tree TREES="us" DELETE=1
	@# Fundamentals is not here any more: it walks every symbol and took over
	@# ten hours on 2026-10-08. It runs weekly and on demand
	@# (`make fundamentals-update`).
	@# A last sweep of every folder: it sends and removes whatever a step above
	@# could not, and anything no step names.
	@echo "== stock screener: today's lists and the selection history (ADR-136) =="
	-$(MAKE) --no-print-directory screener
	@echo "== sync and prune =="
	-$(MAKE) sync-cloud
	$(MAKE) prune-local
	@# Files that differ from the bucket are merged into it, rows once, and
	@# deleted (ADR-132). Not ignored: one it cannot merge fails the run, so
	@# daily_guard.sh sends the failure to Telegram.
	@echo "== merge what differs from B2 =="
	$(MAKE) --no-print-directory data-merge-back
	@echo "== landing census =="
	-$(MAKE) --no-print-directory manifest
	@echo "== backup: orders, books, agent memory and local commits (ADR-255) =="
	-@$(MAKE) --no-print-directory agents-backup

# Mutual fund NAVs. --snapshot-only is what `daily` runs (one request, the
# whole universe); the full history backfill is ~14,000 requests and is a
# one-off, so it is not in the daily path.
mf-ingest:
	@uv run python -m eulerlab.ingest.mf_backfill $(if $(SNAPSHOT),--snapshot-only,) $(if $(LIMIT),--limit $(LIMIT),) $(if $(PACE),--pace $(PACE),)

# Morningstar star / medalist ratings — the one thing AMFI does not publish.
# Reports how far the name-based join to AMFI reaches, every run, because that
# compromise should stay visible (ADR-039).
morningstar:
	@uv run python -m eulerlab.ingest.morningstar_run $(if $(PACE),--pace $(PACE),) $(if $(NOJOIN),--no-join,)

# Minute-level crypto from Binance's bulk archive. NOT ccxt: five years of 1m
# bars for 20 coins is ~52,000 paginated REST calls versus ~1,200 monthly ZIPs.
# FX minute bars from Dukascopy's public tick feed. Resumable: a day already on
# disk costs no requests, so run it repeatedly rather than once for ten years.
fx:
	@uv run python -m eulerlab.ingest.fx_backfill $(if $(PAIRS),--pairs $(PAIRS),) $(if $(YEARS),--years $(YEARS),) $(if $(PACE),--pace $(PACE),) $(if $(LIMIT),--limit $(LIMIT),)

# FX in bulk from FXCM's weekly candle files. This is the backfill path; `make
# fx` (Dukascopy, per hour) is 100x slower and kept only as a second opinion.
# Sector, market cap and headline ratios, reduced from the fundamentals tree to
# one small JSON. 2,353 Parquet files is far too slow for a screen that should
# feel instant.
# The ForexFactory weekly calendar. History has to be accumulated - the feed
# publishes one week and has no past endpoint - so this runs daily and merges.
calendar:
	@uv run python -m eulerlab.ingest.forexfactory

news:
	@uv run python -m eulerlab.ingest.news

# Market-wide and geopolitical news for the brief, with its tone (ADR-134).
market-news:
	@uv run python -m eulerlab.ingest.market_news

# Counts every landing tree once, so the capability matrix never lists the
# bucket to render. Runs at the end of `daily`, after the sync has settled.
# One sweep of index levels, movers and sector performance. Landed rather than
# fetched per page render: a sweep is 29 FMP calls against a 250/day free
# budget, so rendering it live would spend the day's allowance before lunch.
# Fills the window the monthly archive does not cover yet. Binance publishes
# months after they end, so without this the corpus stops at the last
# month-end however often the backfill runs.
crypto-fill:
	@uv run python -m eulerlab.ingest.crypto_fill $(if $(SINCE),--since=$(SINCE),)

# US market data from Alpaca. The S&P snapshot is landed dated and used for
# labelling only — ADR-008 rejects published index membership for selecting a
# backtest universe, because today's list applied across history drops
# everything that was removed.
us-sp500:
	@uv run python -c "from eulerlab.ingest import alpaca; n,e=alpaca.land_sp500(); print(f'{n} constituents{chr(32)}{e}')"

us-bars:
	@uv run python -c "from eulerlab.ingest import alpaca; s=alpaca.sp500_symbols(); w,n,e=alpaca.land_bars([*s, 'SPY'], start='$(FROM)' or '2016-01-01'); print(f'{w} symbols, {n:,} bars {e}')"

# Fetch, sync and prune a batch at a time: the full window is ~3 GB against
# ~4 GB of free disk, so landing it all and syncing afterwards would run out.
us-minute:
	@uv run python -m eulerlab.ingest.us_minute $(if $(LIMIT),--limit $(LIMIT),) $(if $(FROM),--start $(FROM),) $(if $(BATCH),--batch $(BATCH),)

# Delta's own candles. Held even though the venue difference is immaterial —
# measured 2026-08-25, Delta's BTCUSD perpetual and Binance's BTCUSDT spot
# agree within 0.026% on daily closes against a 0.118% round-trip fee.
delta-candles:
	@uv run python -c "from eulerlab.ingest import delta; n,e=delta.land_candles(); print(f'{n:,} rows {e}')"

# The derived US panel the snapshot reads. Built once from the landed bars —
# 36,446 monthly files live in B2, and touching them per request is the
# mistake this platform has made twice already.
# Sweep every strategy on the market its paper tested. NOT in `daily`: every
# configuration evaluated is permanent and raises the deflated-Sharpe bar for
# every result this platform will ever produce, so it runs when an operator
# asks for it and never on a timer.
#
#   make optimize DRY=1        evaluate without spending trials
#   make optimize ONLY=orb_breakout
optimize:
	@uv run python -m eulerlab.optimize_run $(if $(DRY),--dry-run,) $(if $(ONLY),--only $(ONLY),) $(if $(FROM),--start $(FROM),) $(if $(TO),--end $(TO),)

# Run every swept strategy once on the parameters it actually uses, and cache
# the result the library shows. Spends no trials: it re-runs only settings a
# recorded sweep already contains.
adopted-results:
	@uv run python -m eulerlab.adopted_run $(if $(ONLY),--only $(ONLY),)

# Run every strategy on US equity, whatever market its paper used. Asks whether
# a signal works on QQQ at all, which for the ten crypto signals is a question
# nothing here has answered. Spends one trial per strategy: a signal on a new
# instrument is a new configuration.
us-all:
	@uv run python -m eulerlab.us_all_run $(if $(ONLY),--only $(ONLY),)

# Walk-forward a strategy's sweep and estimate its probability of backtest
# overfitting. Spends no trials: candidates are evaluated once and the sessions
# re-partitioned. `make walk STRATEGY=ou_reversion_in`
walk:
	@uv run python -m eulerlab.walk_run $(STRATEGY)

# Keep one stored run per strategy — the adopted one — and drop superseded
# payloads. The *count* each keeper stands in for is preserved, so the
# selection-bias denominator is unchanged. Dry by default; --apply to write.
prune-runs:
	@uv run python -m eulerlab.prune_runs $(if $(APPLY),--apply,)

# Where every result and trial lives, and which of them the noise bar is
# charged for. Read-only.
evidence:
	@uv run python -m eulerlab.evidence

build-us-panel:
	@uv run python -m eulerlab.features.us_panel

us-actions:
	@uv run python -c "from eulerlab.ingest import alpaca; s=alpaca.sp500_symbols(); n,e=alpaca.land_actions(s, start='2016-01-01'); print(f'{n:,} rows {e}')"

us-news:
	@uv run python -c "from eulerlab.ingest import alpaca; s=alpaca.sp500_symbols(); n,e=alpaca.land_news(s, start='2026-06-01'); print(f'{n:,} rows {e}')"

world:
	@uv run python -m eulerlab.indices

manifest:
	@uv run python -m eulerlab.ingest.manifest

fmp-probe:
	@uv run python -m eulerlab.ingest.fmp --probe

fmp-news:
	@uv run python -m eulerlab.ingest.fmp

company-digest:
	@uv run python -c "from eulerlab.features import company; d=company.build_digest(); p=company.save_digest(d); print(f'{len(d):,} companies -> {p}')"

fx-bulk:
	@uv run python -m eulerlab.ingest.fx_bulk_backfill $(if $(PAIRS),--pairs $(PAIRS),) $(if $(FROM),--from-year $(FROM),) $(if $(TO),--to-year $(TO),)

crypto:
	@uv run python -m eulerlab.ingest.crypto_backfill $(if $(COINS),--coins $(COINS),) $(if $(YEARS),--years $(YEARS),) $(if $(PACE),--pace $(PACE),) $(if $(VERIFY),--verify,) $(if $(UNIVERSE),--universe-only,)

# Round 2: five BTC swing S/R rules on daily/4h levels with 1h entries, Delta
# Exchange India costs (research 232, H-0358 to H-0362). CSV= minute files, oldest first.
crypto-sr-swing:
	@uv run python -m eulerlab.strategies.studies.crypto_sr_swing --csv $(CSV) --out logs/crypto-sr-swing

# Round 3 (research 233): seven S/R level methods scored against shuffled
# prices, and S/R as features in a walk-forward 4h model (H-0363). CSV= minute files, oldest first.
crypto-sr-quality:
	@uv run python -m eulerlab.strategies.studies.crypto_sr_quality --csv $(CSV) --out logs/crypto-sr-quality

crypto-sr-features:
	@uv run python -m eulerlab.strategies.studies.crypto_sr_features --csv $(CSV) --out logs/crypto-sr-features

# Round 4 (research 234): six BTC reversion and fair value gap cards, check year
# first, 2021-2025 only for those positive there. CSV= minute files, oldest first.
crypto-reversion:
	@uv run python -m eulerlab.strategies.studies.crypto_reversion --csv $(CSV) --out logs/crypto-reversion

# Round 5 (research 235): five BTC minute-level scalping cards, check year first,
# then 1 h and 4 h holds if none passes. CSV= minute files, oldest first.
crypto-scalp:
	@uv run python -m eulerlab.strategies.studies.crypto_scalp --csv $(CSV) --out logs/crypto-scalp

# Research 242 (H-0391 to H-0395): five event-day stock rules at 1x, then leverage on
# the passes and on the paper-rated books. DIR= the folder of exported files.
event-day-rules:
	@uv run python -m eulerlab.strategies.studies.event_day_rules --dir $(DIR)

# Research 238: three crypto rules held inside Delta's free-close window, and two
# Indian stock rules (closing-auction dips, ADR gaps). DIR= the exported files.
crypto-fast-window:
	@uv run python -m eulerlab.strategies.studies.crypto_fast_window --dir $(DIR) --out logs/crypto-fast-window

# The operator's gold opening-range rule (H-0390, research 241). DIR= the landed folder.
gold-orb-gap:
	@uv run python -m eulerlab.strategies.studies.gold_orb_gap --fetch --dir $(DIR) --out logs/gold-orb-gap

# Six rules on Delta's low-fee gold, silver and stock contracts (research 240). DIR= the landed folder.
low-fee-scalps:
	@uv run python -m eulerlab.strategies.studies.low_fee_scalps --fetch --dir $(DIR) --out logs/low-fee-scalps

# Buy crashes only, on 20 other coins (H-0383). DIR= the archive folder.
crypto-flush-versions-crash:
	@uv run python -m eulerlab.strategies.studies.crypto_flush_versions --crash --fetch --dir $(DIR) --out logs/crypto-flush-versions-crash

# Three flush-fade versions on six new coins (research 239). DIR= the archive folder.
crypto-flush-versions:
	@uv run python -m eulerlab.strategies.studies.crypto_flush_versions --fetch --dir $(DIR) --out logs/crypto-flush-versions

auction-adr:
	@uv run python -m eulerlab.strategies.studies.auction_and_adr --dir $(DIR) --out logs/auction-adr

# Is the archive worth trusting? Internal coherence always; the Coinbase
# Five BTC intraday support/resistance rules on 1h/15m levels and 5m entries,
# exits walked on 1m bars, with fees and slippage (research 231, H-0353 to
# H-0357). CSV= an exported minute file; without it, the crypto store (B2).
crypto-sr:
	@uv run python -m eulerlab.strategies.studies.crypto_sr_five $(if $(CSV),--csv $(CSV),) $(if $(SYMBOL),--symbol $(SYMBOL),) --out logs/crypto-sr

# cross-check needs `uv sync --extra crypto`.
check-crypto:
	@uv run python -m eulerlab.quality.crypto_check $(if $(NOCROSS),--no-cross,) $(if $(SYMBOLS),--symbols $(SYMBOLS),)

# Install / inspect the launchd job that actually runs `make daily`.
schedule:
	@uv run python tools/schedule_daily.py $(if $(ACTION),$(ACTION),status) $(if $(JOB),--job $(JOB),) $(if $(HOUR),--hour $(HOUR),) $(if $(MINUTE),--minute $(MINUTE),)

# The project's own auditor: defect shapes this codebase actually produces,
# a smoke run of every registered strategy, and the strategy-to-file map.
# REVIEW=1 adds an advisory model pass over the working diff.
audit:
	@uv run python -m eulerlab.audit $(if $(REVIEW),--review,) $(if $(PROVIDER),--provider $(PROVIDER),)

audit-strategies:
	@uv run python -m eulerlab.audit --inventory

# Repo hygiene (ADR-161). `make hygiene` fails on new dead modules, duplicate
# functions, shared ADR/research numbers, duplicate cards or tracked junk; known
# debt sits in tools/hygiene_baseline.json. `make check` is the gate to run
# before merging any branch (agent or thread) into main.
hygiene:
	@uv run python tools/hygiene.py

hygiene-report:
	@uv run python tools/hygiene.py --report
	@uv run python tools/hook_witness.py report
	@uvx vulture src/eulerlab --min-confidence 60 2>/dev/null | grep -v "/api/" | grep -E "unused (function|class|method)" || true

hygiene-rebaseline:
	@uv run python tools/hygiene.py --rebaseline

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run python tools/hygiene.py
	uv run python tools/docs_check.py
	uv run pytest -q --durations=10 $(PYTEST_PARALLEL)
