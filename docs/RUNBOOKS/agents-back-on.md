# The agents are not working, or their schedule is off

**Symptom.** The AI tab shows no run today. `make schedule` lists the agent jobs
as not installed. Or tasks pile up as blocked with "No model could answer".

**Diagnosis.** In this order:

| Check | Command | Good |
|---|---|---|
| Are they halted? | `make health` | no halt shown |
| Did you stop or pause them? | `uv run python -m eulerlab.agents.controls status` | "The office is open.", and no desk listed as paused |
| Is there disk space? | `df -h .` | at least 20 GB free. On 24 December 2026 it was 2.4 GB |
| Does a model answer? | `make agent NAME=market_brief` | the run ends `ok`; a note says so if the backup answered |
| What is stuck? | `make agents-tidy` | it only prints |

**Fix.**

1. Free disk space first. The daily job downloads before it uploads and deletes,
   so a full disk stops it halfway.
2. Put credit on the Anthropic key, or accept that a Groq outage means waiting.
3. `make agents-tidy APPLY=1` clears the old stuck tasks.
4. Switch the jobs on, one a line:

   ```
   make schedule ACTION=install JOB=daily
   make schedule ACTION=install JOB=agents-preopen
   make schedule ACTION=install JOB=agents-close
   make schedule ACTION=install JOB=agents-ideas
   make schedule ACTION=install JOB=agents-weekly
   make schedule ACTION=install JOB=data-watch
   make schedule ACTION=install JOB=halt-watch
   ```

**Does the daily job delete the options download?** No. It deletes only files
under `data/landing` that B2 already holds at the same size
(`tests/test_prune_local.py`). The minute options are in `data/options_minute`.

**Prevention.** A run that finds no model makes its task wait and try again
(ADR-242), and the watchdog raises one alert for the whole outage.
