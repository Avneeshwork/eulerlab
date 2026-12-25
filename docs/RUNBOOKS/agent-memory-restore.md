# The agents' memory, an order journal, a paper book or local commits are lost

**Symptom.** `data/agents/`, `research/agent_drafts/` or `research/papers/` is missing
or damaged (a new Mac, a failed disk, a bad edit), or the trial ledger is gone.

The same steps bring back `data/oms/`, `data/live_money/`, `data/deployments/`,
`data/manual/`, `data/desk/` and `data/jobs/` (ADR-255).

**Diagnosis.** `make agents-backup DRY=1` says what differs from the bucket. The
bucket holds the last copy sent by `make agents-ideas` or `make daily-run`; `make health` says when.

**Fix.**
1. Move the damaged folder aside, so its place is empty: `mv data/agents data/agents.broken`.
2. `make agents-restore`. It writes only into missing or empty folders and says
   which it refused.
3. For an older copy of one file, B2 keeps earlier versions (A-098): read them with
   `S3ObjectStore.versions(key)` and `get_version`.
4. Run `make verify`, then `make agents-backup` once so the bucket and disk agree.

**Commits that were only on the lost machine.** Clone from GitHub, restore as above,
then `git fetch data/git_backup/unpushed.bundle 'refs/*:refs/restored/*'`. Branches
are under `refs/restored/heads/`; edits not yet committed are
`refs/restored/backup/work-in-progress`. Files git was never told about are not in it.

**With a live position open**, stop first and check the broker's own order book:
it is the source of truth, and a restored journal can be a day old.

**Prevention.** The backup runs every day at the end of `make agents-ideas` and
`make daily-run`. Never
delete the bucket's `memory/` or `derived/trials.jsonl` keys.
