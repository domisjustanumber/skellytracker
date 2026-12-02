#!/usr/bin/env bash
# Evidence of ADR-C75N, for the study of 2026-11-17 of how to turn a JPEG frame (skellyspecs ADR-P245). No test runs it.
# A cleanup on 2026-12-02 replaced its local paths with PROJECT, FRAMES and the folder of this file. The logic did not change.
# PROJECT: a checkout of the branch dom/native-jpeg of 2026-11-17. FRAMES: the frame folder (see bench.py).
# The log goes next to this file: it is raw output, do not commit it.
# Wait (poll 45 s, max 30 min) for: no other python on the GPU and CPU load < 15 %; then run bench.py <part>.
: "${PROJECT:?set PROJECT to the checkout that runs the script}" "${FRAMES:?set FRAMES to the frame folder}"
R=$(cd "$(dirname "$0")" && pwd)
part=$1; script=${2:-bench.py}
log=$R/${script%.py}_$part.log
: > $log
for i in $(seq 1 40); do
  gpu=$(nvidia-smi --query-compute-apps=pid,name --format=csv,noheader | grep -a -i -c python)
  cpu=$(powershell -NoProfile -c "(Get-Counter '\Processor(_Total)\% Processor Time' -SampleInterval 1 -MaxSamples 3).CounterSamples.CookedValue | Measure-Object -Average | % Average" | tr -d '\r' | cut -d. -f1)
  echo "gate $(date +%H:%M:%S): python on GPU=$gpu cpu=$cpu%" >> $log
  if [ "$gpu" = "0" ] && [ "${cpu:-100}" -lt 15 ]; then quiet=1; break; fi
  [ $i -ge 40 ] && break
  sleep 45
done
echo "gate result: quiet=${quiet:-0}" >> $log
cd "$PROJECT" && uv run --no-sync python -B "$R/$script" $part "$FRAMES" 2>&1 | tr -d '\000' | grep -a -v -E "nvjpeg2k|nvtiff|nvJPEG2000|nvTIFF|PrimaryCtx|tensorrt_rtx|ModelImporter|Node name|importerUtils|Invalid Node|ITensor::" >> $log
