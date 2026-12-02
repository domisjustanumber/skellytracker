#!/usr/bin/env bash
# Evidence of ADR-C75N, for ADR-C9ME (steps a and b) and ADR-J9KX (step full). No test runs it.
# A cleanup on 2026-12-02 replaced its local paths with PROJECT and with the folder of this file. The logic did not change.
# PROJECT: a checkout of skellytracker at commit cb1fc310 (the OLD environment of drive.py).
# Resume of Deliverable 3 (OLD env, cuda-cu13 0.3.0). Usage: bash night.sh [a] [b] [full] [clean]
#   a     D3a: 49 more sleep-15 runs, telemetry on (with the 11 runs of the day: 60)
#   b     D3b: 6 rounds of 10 control (telemetry on) + 20 switch (ORT_DISABLE_TELEMETRY=1 preset), sleep-15 reproducer
#   full  optional: 6 rounds of 10 control + 20 switch with the full-length S3 config (wrap.py + measure.py, EXIT_MODE normal)
#   clean delete the folder .onnxruntime and the registry key .onnxruntime, and print that both are gone
# Rows: rows.jsonl (one JSON per run). A file STOP in this folder ends a loop before its next run; delete it first.
: "${PROJECT:?set PROJECT to a checkout of skellytracker at commit cb1fc310}"
cd "$(dirname "$0")" || exit 2
rm -f STOP
D=(uv run --project "$PROJECT" --no-sync python -B drive.py --env OLD --old-project "$PROJECT" --no-clean)
for s in "$@"; do
  case $s in
  a) "${D[@]}" --label D3a_sleep15 --switch unset --sleep 15 --runs 49 ;;
  b) for r in 1 2 3 4 5 6; do
       "${D[@]}" --label D3b_ctrl_sleep15 --switch unset --sleep 15 --runs 10
       "${D[@]}" --label D3b_switch_sleep15 --switch preset --sleep 15 --runs 20
     done ;;
  full) for r in 1 2 3 4 5 6; do
       "${D[@]}" --label D3b_ctrl_full --switch unset --cmd measure --runs 10 --max-s 200
       "${D[@]}" --label D3b_switch_full --switch preset --cmd measure --runs 20 --max-s 200
     done ;;
  clean) uv run --project "$PROJECT" --no-sync python -B -c "import drive; drive.clean(); print('db dir exists:', drive.DB_DIR.exists(), 'reg key exists:', drive.reg_exists())" ;;
  esac
done
echo night done
