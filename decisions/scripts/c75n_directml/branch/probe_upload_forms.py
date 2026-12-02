"""Scratch probe: other DML upload forms into a package session.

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
from skellytracker.core.eps.session import build_session, run_preprocess

model = load_detector_sidecar("yolox-person@openmmlab-exporter")
g = build_preprocess_graph(model, "m", "fp32", [(1280, 720)], 1)
g.graph.output.remove(next(o for o in g.graph.output if o.name == "pixels"))
pre, rep = build_session(g.SerializeToString(), execution_provider="directml")
index = np.array([0], np.int64)
def up_inplace(f):
    v = ort.OrtValue.ortvalue_from_shape_and_type(list(f.shape), np.uint8, "dml", 0); v.update_inplace(f); return v  # noqa: E702
forms = {"from_numpy_dml": lambda f: ort.OrtValue.ortvalue_from_numpy(f, "dml", 0), "shape_and_type_update_inplace": up_inplace,
         "host_ortvalue": lambda f: ort.OrtValue.ortvalue_from_numpy(f)}
for name, up in forms.items():
    bad = 0
    for i in range(30):
        f = np.random.default_rng(i).integers(0, 255, (720, 1280, 3), np.uint8)
        try:
            a = run_preprocess(pre, [up(f)], index, None, "dml", 0).numpy()
        except Exception as e:
            print(name, "raised", type(e).__name__, str(e)[:200]); break  # noqa: E702
        bad += not np.array_equal(a, pre.run(["tensor"], {"frame_0": f, "index": index})[0])
    print(name, "unequal", bad, "of 30", flush=True)
