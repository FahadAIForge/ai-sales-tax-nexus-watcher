#!/bin/bash
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
URL="${NEXUS_URL:-http://localhost:5678/webhook/nexus-check}"
run_one() {
  local key="$1"; local payload="$DIR/tests/test-${key}.json"; local out="$DIR/tests/test-${key}-response.json"
  echo "=== TEST $key $(TZ=America/Los_Angeles date '+%H:%M:%S PST') ==="
  local code start end elapsed
  start=$(date +%s)
  code=$(curl -s -o "$out" -w "%{http_code}" --max-time 240 -X POST "$URL" -H "Content-Type: application/json" --data @"$payload")
  end=$(date +%s); elapsed=$((end - start))
  echo "HTTP $code in ${elapsed}s"
  if [ "$code" = "200" ]; then python3 - "$out" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
print("ranking:", d.get("ranking"), "counts:", d.get("counts"), "alerts:", d.get("alert_list"), "review:", d.get("review_list"), "registered:", d.get("already_registered_list"))
for t in d.get("states", []):
    print(" ", t["state_id"], t["state"], t.get("sales"), t.get("sales_pct"), "%", t.get("transactions"), "txn", t.get("transactions_pct"), "%", t.get("status"), "head", t.get("headroom_to_sales_threshold"), "over", t.get("overage_over_sales_threshold"), "txn_needed", t.get("transactions_needed"), "months", t.get("months_to_sales_threshold"), "rank", t.get("rank"), "| brief:", (t.get("accountant_brief") or "-")[:260])
PYEOF
  else echo "FAILED - see $out"; head -c 500 "$out"; echo; fi
}
if [ $# -gt 0 ]; then for k in "$@"; do run_one "$k"; done; else
run_one T2; sleep 75; run_one T1; sleep 75; run_one T3; sleep 75; run_one T4; sleep 75; run_one T5
fi
