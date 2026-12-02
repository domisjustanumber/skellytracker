"""Scratch runner (not in git): run_jpeg_certification(ep) and write the JSON result. Usage: cert.py <ep|none> <out.json>

Evidence of ADR-C75N, for the DirectML evidence of 2026-11-19 that ADR-W4NW cites (package sessions).
It ran in a checkout of the branch dom/native-jpeg of 2026-11-19 with onnxruntime-windowsml 1.30.0; the exact
commit is not recorded. Run it there with `uv run --no-sync python -B <file> [args]`. It has no local path; the
logic did not change. No test runs it.
It made the counts of ADR-W4NW: device_handover 300 of 300 equal, frame_upload 25 of 50 unequal, and the
equal pipeline outputs of gpu and cpu on 8 frames.
"""
import collections
import json
import sys
import time

from skellytracker.core.decode.certification import run_jpeg_certification

ep = None if sys.argv[1] == "none" else sys.argv[1]
start = time.time()
result = run_jpeg_certification(ep, progress=lambda name: print("..", name, flush=True))
with open(sys.argv[2], "w", encoding="utf-8") as handle:
    json.dump(result, handle, indent=1, allow_nan=False)
print("seconds", round(time.time() - start), "counts", dict(collections.Counter(c["result"] for c in result["checks"])))
print("facts.ep", result["facts"]["ep"])
for c in result["checks"]:
    if c["result"] == "fail" or c["name"].startswith(("preprocess_graph_amd_ep", "pipeline_amd_ep")):
        print(c["result"], c["reason"], c["name"], c["numbers"], c["detail"][:300], c["warnings"])
print("RESULT-PRINTED", flush=True)
