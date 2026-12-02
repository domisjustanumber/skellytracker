"""Scratch probe: the upload race with a classic DML session and with the package session; and with sleep.

Evidence of ADR-C75N, for the DirectML evidence of 2026-11-19 that ADR-W4NW cites (package sessions).
It ran in a checkout of the branch dom/native-jpeg of 2026-11-19 with onnxruntime-windowsml 1.30.0; the exact
commit is not recorded. Run it there with `uv run --no-sync python -B <file> [args]`. It has no local path; the
logic did not change. No test runs it.
Usage: probe_race2.py classic|package <sleep_seconds>. Its output was not kept.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import sys, time  # noqa: E401
import numpy as np
import onnxruntime as ort
from skellytracker.core.detectors.catalog import load_detector_sidecar
from skellytracker.core.detectors.processing.pre.graph import build_preprocess_graph
from skellytracker.core.eps.session import build_session, run_preprocess

model = load_detector_sidecar("yolox-person@openmmlab-exporter")
g = build_preprocess_graph(model, "m", "fp32", [(1280, 720)], 1)
g.graph.output.remove(next(o for o in g.graph.output if o.name == "pixels"))
kind, wait = sys.argv[1], float(sys.argv[2])
if kind == "classic":
    so = ort.SessionOptions(); so.log_severity_level = 3  # noqa: E702
    session = ort.InferenceSession(g.SerializeToString(), so, providers=[("DmlExecutionProvider", {"device_id": 0})])
else:
    session, _ = build_session(g.SerializeToString(), execution_provider="directml")
index = np.array([0], np.int64)
bad = 0
for i in range(100):
    frame = np.random.default_rng(i).integers(0, 255, (720, 1280, 3), np.uint8)
    up = ort.OrtValue.ortvalue_from_numpy(frame, "dml", 0)
    if wait:
        time.sleep(wait)
    a = run_preprocess(session, [up], index, None, "dml", 0).numpy()
    bad += not np.array_equal(a, session.run(["tensor"], {"frame_0": frame, "index": index})[0])
print(kind, "wait", wait, "unequal", bad, "of 100", flush=True)
