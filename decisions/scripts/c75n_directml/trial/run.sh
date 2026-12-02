#!/bin/sh
# Evidence of ADR-C75N, for the DirectML trial of 2026-11-18 (ADR-W4NW). No test runs it.
# A cleanup on 2026-12-02 replaced its local paths with paths relative to this file. The logic did not change.
# usage: run.sh <script.py> <timeout_seconds> [args]; waits while another python process is on the GPU
T=$(cd "$(dirname "$0")/.." && pwd)
s=$1; to=$2; shift 2
for i in $(seq 1 60); do
  busy=$(nvidia-smi --query-compute-apps=pid,name --format=csv,noheader | grep -i python)
  [ -z "$busy" ] && break
  echo "GPU busy: $busy; waiting 30 s"; sleep 30
done
[ -n "$busy" ] && { echo "GPU still busy, giving up"; exit 3; }
date
cd $T/trial && PYTHONPATH="$(cygpath -w $T/src)" timeout -k 10 $to uv run --project $T/../../.. --no-sync python -B $T/trial/$s "$@"
echo "exit $?"; date
