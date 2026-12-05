#!/usr/bin/env bash
# Reproduce the evaluation results of the README (section 4) with Docker, and compare them
# with the committed ones. Needs only Docker with GPU support; about 6 minutes on one
# RTX 4090 after the first start.
#
#   scripts/reproduce_quality.sh            # results in results/quality/
#   RUNS=1 scripts/reproduce_quality.sh     # one end-to-end run per set instead of three
#
# Results go to a separate folder, so the committed ones in docs/results/ stay as they are.
set -euo pipefail
cd "$(dirname "$0")/.."

OUT=${OUT:-results/quality}
RUNS=${RUNS:-3}
mkdir -p "$OUT"
OUT=$(realpath "$OUT")
chmod a+rwx "$OUT"  # the container runs as a non-root user whose uid may differ from yours
LOG="$OUT/run.log"
: > "$LOG"

echo "Starting the system (the first start downloads the models and indexes the Act)…"
docker compose up -d --build --wait api >> "$LOG" 2>&1 \
  || { tail -30 "$LOG"; echo "the system did not start (full log: $LOG)"; exit 1; }

# Each step's full output goes to the log; it is shown if a step fails.
run() {
  docker compose run --rm -T -v "$OUT:/out" api "$@" >> "$LOG" 2>&1 \
    || { tail -30 "$LOG"; echo "failed: $*  (full log: $LOG)"; exit 1; }
}

echo "Retrieval (42 search queries, dev and test questions)…"
for set in retrieval dev test; do
  run aiact eval retrieval --set "$set" --subgraph --out-dir /out
done

echo "End to end, $RUNS run(s) per set…"
for set in dev test; do
  run aiact eval agent --set "$set" --repeat "$RUNS" --out-dir /out
done

python3 scripts/compare_results.py quality "$OUT"
echo
echo "Reports: $OUT/"
