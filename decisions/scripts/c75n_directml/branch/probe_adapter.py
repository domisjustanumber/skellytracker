"""Scratch probe: output bound to a DML device id that is not the adapter of the session.

Evidence of ADR-C75N, for the DirectML evidence of 2026-11-19 that ADR-W4NW cites (package sessions).
It ran in a checkout of the branch dom/native-jpeg of 2026-11-19 with onnxruntime-windowsml 1.30.0; the exact
commit is not recorded. Run it there with `uv run --no-sync python -B <file> [args]`. It has no local path; the
logic did not change. No test runs it.
Usage: probe_adapter.py [device_key]. Its output was not kept.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import sys
import numpy as np
import onnxruntime as ort
from skellytracker.core.detectors.catalog import load_detector_sidecar
from skellytracker.core.detectors.processing.pre.graph import build_preprocess_graph
from skellytracker.core.eps.session import build_session, run_bound, run_preprocess
from onnx import TensorProto, numpy_helper, helper as oh

device_key = sys.argv[1] if len(sys.argv) > 1 else None
model = load_detector_sidecar("yolox-person@openmmlab-exporter")
g = build_preprocess_graph(model, "m", "fp32", [(1280, 720)], 1)
g.graph.output.remove(next(o for o in g.graph.output if o.name == "pixels"))
pre, rep = build_session(g.SerializeToString(), execution_provider="directml", device_key=device_key)
print("session", rep.device_key, rep.device_name, "ep_device_id", rep.ep_device_id)
nodes = [oh.make_node("Mul", ["x", "scale"], ["y"])]
tiny = oh.make_model(oh.make_graph(nodes, "h", [oh.make_tensor_value_info("x", TensorProto.FLOAT, ["b", 3, "h", "w"])],
                     [oh.make_tensor_value_info("y", TensorProto.FLOAT, None)], [numpy_helper.from_array(np.array(0.5, np.float32), "scale")]),
                     opset_imports=[oh.make_opsetid("", 17)]); tiny.ir_version = 9  # noqa: E702
second, rep2 = build_session(tiny.SerializeToString(), execution_provider="directml", device_key=device_key)
index = np.array([0], np.int64)
f = np.random.default_rng(1).integers(0, 255, (720, 1280, 3), np.uint8)
host = pre.run(["tensor"], {"frame_0": f, "index": index})[0]
for out_id in (0, 1, 2):
    try:
        t = run_preprocess(pre, [ort.OrtValue.ortvalue_from_numpy(f)], index, None, "dml", out_id)
        same = None
        (y,) = run_bound(second, "x", ["y"], t)
        print("output id", out_id, "graph equal", same, "second equal", np.array_equal(y, host * 0.5), flush=True)
    except Exception as e:
        print("output id", out_id, "raised", type(e).__name__, str(e)[:1200], flush=True)
