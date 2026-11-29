#!/usr/bin/env bash
# Land Grid-India's daily power reports one financial year at a time (ADR-226).
# Each year is landed, parsed into the store, then uploaded to B2 and deleted
# locally, so the Mac never holds more than a year of PDFs (~600 MB). Safe to
# stop and run again: a day already in the manifest is not fetched again.
set -uo pipefail
cd "$(dirname "$0")/.."
FIRST=${FIRST:-2013}
LAST=${LAST:-$(( $(date +%m) >= 4 ? $(date +%Y) : $(date +%Y) - 1 ))}
for fy in $(seq "$LAST" -1 "$FIRST"); do
  echo "[$(date +%H:%M:%S)] FY $fy"
  ${PY:-uv run python} -u -m eulerlab.ingest.grid_india --from-fy "$fy" --to-fy "$fy"
  ${PY:-uv run python} -m eulerlab.ingest.sync_cloud --only grid_india --then-delete
done
echo "[$(date +%H:%M:%S)] done"
