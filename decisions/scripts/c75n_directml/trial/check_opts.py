"""DML session options: enable_mem_pattern / execution_mode set as advised, not set, and set to the worse values. Writes results/opts.json.

Evidence of ADR-C75N, for the DirectML trial of 2026-11-18 that ADR-W4NW cites. Run it with
`sh run.sh <file> <timeout_seconds> [args]` (common.py gives the layout). It has no local path; the logic did
not change. No test runs it.
ADR-C75N gives its result (results/opts.json).
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
from __future__ import annotations

import traceback

import numpy as np
import onnxruntime as ort

from common import CPU, DML, DML_DEVICE, ZOO_MODELS, assignment, dump, shipped, synth
from check_c import run_bound, run_preprocess, upload
from skellytracker.core.detectors.processing.pre.graph import build_preprocess_graph

VARIANTS = {
    "advised(mem_pattern=False,sequential)": (False, ort.ExecutionMode.ORT_SEQUENTIAL),
    "defaults(not set)": (None, None),
    "mem_pattern=True,parallel": (True, ort.ExecutionMode.ORT_PARALLEL),
}


def make(model, mem, mode):
    so = ort.SessionOptions()
    so.log_severity_level = 1  # show the warnings of the DML EP on stderr
    so.add_session_config_entry("session.record_ep_graph_assignment_info", "1")
    if mem is not None:
        so.enable_mem_pattern = mem
    if mode is not None:
        so.execution_mode = mode
    s = ort.InferenceSession(model, sess_options=so, providers=[(DML, {"device_id": DML_DEVICE}), CPU])
    return s, {"enable_mem_pattern": so.enable_mem_pattern, "execution_mode": str(so.execution_mode)}


def main():
    sidecar, sources, index = shipped("yolox"), [(1280, 720)] * 3, np.array([0, 1, 2], np.int64)
    graph = build_preprocess_graph(sidecar, "n", "fp32", sources, 3).SerializeToString()
    model_path = str(ZOO_MODELS / "object_detectors/yolox-person/yolox-person-n_b3_fp32.onnx")
    frames = [synth(w, h, 70 + i) for i, (w, h) in enumerate(sources)]
    feeds = {f"frame_{i}": f for i, f in enumerate(frames)} | {"index": index}
    out, baseline = {}, None
    for name, (mem, mode) in VARIANTS.items():
        print("=== variant", name, flush=True)
        row = {}
        try:
            pre, row["pre_options_after"] = make(graph, mem, mode)
            model, _ = make(model_path, mem, mode)
            row["placement_pre"] = assignment(pre)
            row["placement_model"] = assignment(model)
            tensor = pre.run(["tensor"], feeds)[0]
            boxes = model.run(None, {model.get_inputs()[0].name: tensor})
            bound = run_bound(model, model.get_inputs()[0].name, run_preprocess(pre, [upload(f) for f in frames], index, None, True), True)
            if baseline is None:
                baseline = (tensor, boxes)
            row["tensor_equal_advised"] = bool(np.array_equal(tensor, baseline[0]))
            row["model_out_equal_advised"] = all(np.array_equal(a, b) for a, b in zip(boxes, baseline[1]))  # noqa: B905
            row["bound_equal_host"] = all(np.array_equal(a, b) for a, b in zip(bound, boxes))  # noqa: B905
        except Exception as error:
            row["error"] = f"{type(error).__name__}: {error}"
            row["trace"] = traceback.format_exc()
        print(name, {k: v for k, v in row.items() if k != "trace"}, flush=True)
        out[name] = row
        dump("opts.json", out)


if __name__ == "__main__":
    main()
