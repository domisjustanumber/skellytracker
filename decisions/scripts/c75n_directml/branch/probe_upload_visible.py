"""Scratch probe: is a single DML upload visible to a package session, with the output in host memory or in DML memory?

Evidence of ADR-C75N, for the DirectML evidence of 2026-11-19 that ADR-W4NW cites (package sessions).
It ran in a checkout of the branch dom/native-jpeg of 2026-11-19 with onnxruntime-windowsml 1.30.0; the exact
commit is not recorded. Run it there with `uv run --no-sync python -B <file> [args]`. It has no local path; the
logic did not change. No test runs it.
Its output was not kept.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import numpy as np
import onnxruntime as ort
from skellytracker.core.detectors.catalog import load_detector_sidecar
from skellytracker.core.detectors.processing.pre.graph import build_preprocess_graph
from skellytracker.core.eps.session import build_session, run_preprocess, run_bound  # noqa: F401

model = load_detector_sidecar("yolox-person@openmmlab-exporter")
g = build_preprocess_graph(model, "m", "fp32", [(1280, 720)], 1)
g.graph.output.remove(next(o for o in g.graph.output if o.name == "pixels"))
pre, _ = build_session(g.SerializeToString(), execution_provider="directml")
index = np.array([0], np.int64)
for out in ("cpu", "dml", "cpu", "dml"):
    bad = 0
    for i in range(20):
        f = np.random.default_rng(1000 + i).integers(0, 255, (720, 1280, 3), np.uint8)
        host = pre.run(["tensor"], {"frame_0": f, "index": index})[0]
        t = run_preprocess(pre, [ort.OrtValue.ortvalue_from_numpy(f, "dml", 0)], index, None, out, 0)
        bad += not np.array_equal(t.numpy(), host)
    print("output", out, "unequal", bad, "of 20", flush=True)
