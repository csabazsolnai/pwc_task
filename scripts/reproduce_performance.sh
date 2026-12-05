#!/usr/bin/env bash
# Reproduce the load test of the README (section 5) with Docker, and compare it with the
# committed results. Needs only Docker with GPU support; about 10 minutes on one RTX 4090.
# Run it on an otherwise idle GPU: latency depends on what else runs on it.
#
#   scripts/reproduce_performance.sh                     # results in results/performance/
#   LEVELS=1:20,4:100 HIGH_LEVELS= scripts/reproduce_performance.sh   # a shorter run
#
# The questions come from the dev, test and retrieval sets in a fixed shuffled order, sent
# to the API with 1, 4 and 8 (then 16 and 32) questions in flight. Results go to a separate
# folder, so the committed ones in docs/results/ stay as they are.
set -euo pipefail
cd "$(dirname "$0")/.."

OUT=${OUT:-results/performance}
LEVELS=${LEVELS:-1:20,4:100,8:100}
HIGH_LEVELS=${HIGH_LEVELS-16:100,32:100}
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
  docker compose run --rm -T -v "$OUT:/out" api \
    aiact loadtest --url http://api:8080 --vllm-url http://vllm:8000 --out-dir /out "$@" \
    >> "$LOG" 2>&1 || { tail -30 "$LOG"; echo "failed: loadtest $*  (full log: $LOG)"; exit 1; }
}

echo "Load test at $LEVELS…"
run --levels "$LEVELS" --name loadtest_checkfix
if [ -n "$HIGH_LEVELS" ]; then
  echo "Peak capacity at $HIGH_LEVELS…"
  run --levels "$HIGH_LEVELS" --name loadtest_checkfix_high
fi

python3 scripts/compare_results.py performance "$OUT"
echo
echo "Reports: $OUT/"
