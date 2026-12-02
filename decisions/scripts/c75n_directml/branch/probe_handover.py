"""Scratch probe: package graph session -> output bound in DML memory -> second package session.

Evidence of ADR-C75N, for the DirectML evidence of 2026-11-19 that ADR-W4NW cites (package sessions).
It ran in a checkout of the branch dom/native-jpeg of 2026-11-19 with onnxruntime-windowsml 1.30.0; the exact
commit is not recorded. Run it there with `uv run --no-sync python -B <file> [args]`. It has no local path; the
logic did not change. No test runs it.
Usage: probe_handover.py dml|cpu <detectors folder of the model zoo>. Its output was not kept.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import sys
import numpy as np
import onnxruntime as ort
from onnx import TensorProto, numpy_helper, helper as oh
from skellytracker.core.detectors.catalog import load_detector_sidecar
from skellytracker.core.detectors.processing.pre.graph import build_preprocess_graph
from skellytracker.core.eps.session import build_session, run_bound, run_preprocess

MAIN_ZOO = sys.argv[2]
model = load_detector_sidecar("yolox-person@openmmlab-exporter")
g = build_preprocess_graph(model, "m", "fp32", [(1280, 720)], 3)
g.graph.output.remove(next(o for o in g.graph.output if o.name == "pixels"))
pre, rep = build_session(g.SerializeToString(), execution_provider="directml")
nodes = [oh.make_node("Mul", ["x", "scale"], ["half"]), oh.make_node("Add", ["half", "one"], ["y"])]
inits = [numpy_helper.from_array(np.array(0.5, np.float32), "scale"), numpy_helper.from_array(np.array(1.0, np.float32), "one")]
tiny = oh.make_model(oh.make_graph(nodes, "h", [oh.make_tensor_value_info("x", TensorProto.FLOAT, ["b", 3, "h", "w"])],
                                   [oh.make_tensor_value_info("y", TensorProto.FLOAT, None)], inits), opset_imports=[oh.make_opsetid("", 17)])
tiny.ir_version = 9
seconds = {"tiny": build_session(tiny.SerializeToString(), execution_provider="directml")[0],
           "yolox_m_fp32": build_session(MAIN_ZOO + "/object_detectors/yolox-person/yolox-person-m_b3_fp32.onnx", execution_provider="directml")[0]}
index = np.array([0, 0, 0], np.int64)
frame_mode = sys.argv[1]
for name, second in seconds.items():
    iname = second.get_inputs()[0].name
    onames = [o.name for o in second.get_outputs()]
    bad, first = 0, None
    for i in range(100):
        frame = np.random.default_rng(i).integers(0, 255, (720, 1280, 3), np.uint8)
        up = ort.OrtValue.ortvalue_from_numpy(frame, "dml", 0) if frame_mode == "dml" else ort.OrtValue.ortvalue_from_numpy(frame)
        t = run_preprocess(pre, [up], index, None, "dml", 0)
        got = run_bound(second, iname, onames, t)
        want = second.run(onames, {iname: pre.run(["tensor"], {"frame_0": frame, "index": index})[0]})
        if not all(np.array_equal(a, b) for a, b in zip(got, want)):  # noqa: B905
            bad += 1
            first = i if first is None else first
    print("frames", frame_mode, "second", name, "unequal", bad, "of 100 first", first, flush=True)
