"""Check C, tight variant: preprocess -> model back to back, model output also kept in DML memory, no sync and no host
copy until the end, the preprocess tensor dropped at once (the allocator can reuse it). Then compare each output with the
host route. Writes results/c_tight.json. Usage: check_c_tight.py [iterations]

Evidence of ADR-C75N, for the DirectML trial of 2026-11-18 that ADR-W4NW cites. Run it with
`sh run.sh <file> <timeout_seconds> [args]` (common.py gives the layout). It has no local path; the logic did
not change. No test runs it.
ADR-C75N gives its result (results/c_tight.json).
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
from __future__ import annotations

import sys
import time

import numpy as np

from common import DML, DML_DEVICE, ZOO_MODELS, dump, session, shipped
from check_c import frames_for, run_preprocess, tiny_models, upload
from skellytracker.core.detectors.processing.pre.graph import build_preprocess_graph

N = int(sys.argv[1]) if len(sys.argv) > 1 else 300


def main():
    sidecar, sources, index = shipped("yolox"), [(1280, 720)] * 3, [0, 1, 2]
    pre = session(build_preprocess_graph(sidecar, "n", "fp32", sources, 3).SerializeToString(), DML)
    out = {}
    models = {"conv3x3": tiny_models([3, 3, 416, 416])["conv3x3"],
              "yolox-person-n_b3_fp32": str(ZOO_MODELS / "object_detectors/yolox-person/yolox-person-n_b3_fp32.onnx")}
    for name, src in models.items():
        model = session(src, DML)
        name_in, outs = model.get_inputs()[0].name, [o.name for o in model.get_outputs()]
        kept, start = [], time.perf_counter()
        for i in range(N):
            tensor = run_preprocess(pre, [upload(x) for x in frames_for(sources, 5000 + i)], index, None, False)
            bound = model.io_binding()
            bound.bind_ortvalue_input(name_in, tensor)
            for o in outs:
                bound.bind_output(o, "dml", DML_DEVICE)
            model.run_with_iobinding(bound)
            kept.append(bound.get_outputs())
            del tensor, bound
        gpu_seconds = time.perf_counter() - start
        mismatches, first = 0, None
        for i, values in enumerate(kept):
            feeds = {f"frame_{j}": x for j, x in enumerate(frames_for(sources, 5000 + i))} | {"index": np.array(index, np.int64)}
            want = model.run(None, {name_in: pre.run(["tensor"], feeds)[0]})
            got = [v.numpy() for v in values]
            if not all(np.array_equal(a, b) for a, b in zip(got, want)):  # noqa: B905
                mismatches += 1
                first = first or {"iteration": i, "max_abs": [float(np.abs(a.astype(np.float64) - b).max()) for a, b in zip(got, want)]}  # noqa: B905
        out[name] = {"iterations": N, "mismatches": mismatches, "first_mismatch": first, "gpu_loop_seconds": round(gpu_seconds, 2),
                     "output_device": kept[0][0].device_name()}
        print(name, out[name], flush=True)
        dump("c_tight.json", out)


if __name__ == "__main__":
    main()
