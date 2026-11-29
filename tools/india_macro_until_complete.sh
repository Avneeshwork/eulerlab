#!/usr/bin/env bash
# Re-run the India macro backfills until a pass has no failures (ADR-223, ADR-224).
# Each pass skips what is already landed, so a retry only fetches the gaps a
# network drop left. Waits for a backfill already running first.
set -uo pipefail
cd "$(dirname "$0")/.."
MAX_PASSES=${MAX_PASSES:-8}
while pgrep -f "eulerlab.ingest.(mospi|rbi) " >/dev/null 2>&1; do sleep 120; done
for pass in $(seq 1 "$MAX_PASSES"); do
  echo "[$(date +%H:%M:%S)] pass $pass"
  uv run python -u -m eulerlab.ingest.mospi --backfill; m=$?
  uv run python -u -m eulerlab.ingest.rbi --from "${FROM:-2012-01}"; r=$?
  uv run python -u -m eulerlab.ingest.ppac; p=$?
  uv run python -u -m eulerlab.ingest.oea; o=$?
  uv run python -u -m eulerlab.ingest.gstn --backfill; g=$?
  if [ $m -eq 0 ] && [ $r -eq 0 ] && [ $p -eq 0 ] && [ $o -eq 0 ] && [ $g -eq 0 ]; then echo "[$(date +%H:%M:%S)] COMPLETE"; exit 0; fi
  sleep 600
done
echo "[$(date +%H:%M:%S)] still failing after $MAX_PASSES passes"; exit 1
