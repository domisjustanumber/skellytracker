"""Check D: rough timing (not a benchmark). yolox letterbox, 3 frames 1280x720, batch 3. Writes results/d.json.

Evidence of ADR-C75N, for the DirectML trial of 2026-11-18 that ADR-W4NW cites. Run it with
`sh run.sh <file> <timeout_seconds> [args]` (common.py gives the layout). It has no local path; the logic did
not change. No test runs it.
ADR-C75N gives its result (results/d.json).
"""
from __future__ import annotations

import time

import numpy as np

from common import CPU, DML, dump, session, shipped, synth
from check_c import run_preprocess, upload
from skellytracker.core.detectors.processing.pre.graph import build_preprocess_graph
from skellytracker.core.detectors.processing.pre.preprocess import preprocess_image

N, WARM = 200, 20


def median_ms(fn):
    for _ in range(WARM):
        fn()
    times = []
    for _ in range(N):
        t = time.perf_counter_ns()
        fn()
        times.append(time.perf_counter_ns() - t)
    return {"median_ms": round(float(np.median(times)) / 1e6, 3), "p90_ms": round(float(np.percentile(times, 90)) / 1e6, 3)}


def main():
    sidecar, sources, index = shipped("yolox"), [(1280, 720)] * 3, np.array([0, 1, 2], np.int64)
    graph = build_preprocess_graph(sidecar, "n", "fp32", sources, 3).SerializeToString()
    frames = [synth(w, h, 50 + i) for i, (w, h) in enumerate(sources)]
    feeds = {f"frame_{i}": f for i, f in enumerate(frames)} | {"index": index}
    dml, cpu = session(graph, DML), session(graph, CPU)
    uploaded = [upload(f) for f in frames]
    out = {
        "note": "rough timing on one machine, not a benchmark; median of 200 calls after 20 warm-up calls",
        "dml_upload_and_graph_bound_ms": median_ms(lambda: run_preprocess(dml, [upload(f) for f in frames], index, None, True)),
        "dml_graph_bound_preuploaded_ms": median_ms(lambda: run_preprocess(dml, uploaded, index, None, True)),
        "dml_graph_host_round_trip_ms": median_ms(lambda: dml.run(["tensor"], feeds)),
        "cpu_ep_graph_ms": median_ms(lambda: cpu.run(["tensor"], feeds)),
        "cpu_preprocess_image_x3_ms": median_ms(lambda: np.stack([preprocess_image(f, sidecar, "n", "fp32")[0] for f in frames])),
    }
    print(out)
    dump("d.json", out)


if __name__ == "__main__":
    main()
