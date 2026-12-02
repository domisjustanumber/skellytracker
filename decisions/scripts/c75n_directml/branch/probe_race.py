"""Scratch probe: is a DML upload complete before the bound graph run reads it?

Evidence of ADR-C75N, for the DirectML evidence of 2026-11-19 that ADR-W4NW cites (package sessions).
It ran in a checkout of the branch dom/native-jpeg of 2026-11-19 with onnxruntime-windowsml 1.30.0; the exact
commit is not recorded. Run it there with `uv run --no-sync python -B <file> [args]`. It has no local path; the
logic did not change. No test runs it.
Usage: probe_race.py <mode> <repeats>; mode readback, bound_first or another word (neither). Its output was not kept.
"""
import sys
import numpy as np
import onnxruntime as ort
from skellytracker.core.detectors.catalog import load_detector_sidecar
from skellytracker.core.detectors.processing.pre.graph import build_preprocess_graph
from skellytracker.core.eps.session import build_session, run_preprocess

model = load_detector_sidecar("yolox-person@openmmlab-exporter")
g = build_preprocess_graph(model, "m", "fp32", [(1280, 720)], 1)
g.graph.output.remove(next(o for o in g.graph.output if o.name == "pixels"))
session, report = build_session(g.SerializeToString(), execution_provider="directml")
index = np.array([0], np.int64)
mode = sys.argv[1]
bad, first = 0, None
for i in range(int(sys.argv[2])):
    frame = np.random.default_rng(i).integers(0, 255, (720, 1280, 3), np.uint8)
    host = session.run(["tensor"], {"frame_0": frame, "index": index})[0] if mode != "bound_first" else None
    up = ort.OrtValue.ortvalue_from_numpy(frame, "dml", 0)
    if mode == "readback":
        up.numpy()
    v = run_preprocess(session, [up], index, None, "dml", 0)
    a = v.numpy()
    if host is None:
        host = session.run(["tensor"], {"frame_0": frame, "index": index})[0]
    if not np.array_equal(a, host):
        bad += 1
        if first is None:
            d = np.abs(a - host)
            first = (i, float(d.max()), float((d > 0).mean()))
print(mode, "unequal", bad, "first", first, flush=True)
