"""Checks A (placement) and B (numerics) of the preprocess graph on the DML EP. Writes results/ab.json.

Evidence of ADR-C75N, for the DirectML trial of 2026-11-18 that ADR-W4NW cites. Run it with
`sh run.sh <file> <timeout_seconds> [args]` (common.py gives the layout). It has no local path; the logic did
not change. No test runs it.
It made the placement and the numbers of the trial bullet of ADR-W4NW (results/ab.json).
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
from __future__ import annotations

import glob
import os
import sys
import time
import traceback

import numpy as np
import onnx

from common import CPU, DML, RESULTS, assignment, dump, far_corner_rois, profile_providers, rois_of, session, shipped, sidecar_of, synth
from skellytracker.core.detectors.processing.pre.graph import affine_crop_theta, build_preprocess_graph
from skellytracker.core.detectors.processing.pre.preprocess import preprocess_image, resize_image
from skellytracker.core.detectors.processing.pre.resize_interpolation import within_resize_limit

SOURCE_SETS = {
    "1x1280x720": [(1280, 720)],
    "1x1920x1080": [(1920, 1080)],
    "mixed720+1080": [(1280, 720), (1920, 1080)],
}
STRESS_SETS = {"1x3840x2160": [(3840, 2160)], "mixed1080+2160": [(1920, 1080), (3840, 2160)]}


def index_of(sources, batch):
    if batch == 1:
        return [len(sources) - 1]
    return [len(sources) - 1, 0, len(sources) - 1] if len(sources) > 1 else [0, 0, 0]


def rois_for(sources, index):
    """Item k: k=0 a far-corner ROI, k=1 an inside ROI, k=2 a turned far-corner ROI, each on the frame of its slot."""
    out = []
    for k, slot in enumerate(index):
        w, h = sources[slot]
        out.append([far_corner_rois(w, h)[0], rois_of(w, h)[0], far_corner_rois(w, h)[2]][k % 3])
    return out


def configs():
    yield "yolox(letterbox-linear-u8)", shipped("yolox"), "n", "fp32", SOURCE_SETS
    yield "rtmw(affine_crop-linear-u8)", shipped("rtmw"), "m", "fp32", SOURCE_SETS | STRESS_SETS
    yield "letterbox-linear-u8-fp16out", sidecar_of("letterbox", "linear", "uint8", "imagenet"), "n", "fp16", SOURCE_SETS
    yield "stretch-linear-u8", sidecar_of("stretch", "linear", "uint8"), "n", "fp32", SOURCE_SETS
    yield "fit-linear-u8", sidecar_of("fit", "linear", "uint8"), "n", "fp32", SOURCE_SETS
    yield "letterbox-nearest-u8", sidecar_of("letterbox", "nearest", "uint8"), "n", "fp32", SOURCE_SETS
    yield "stretch-nearest-f32", sidecar_of("stretch", "nearest", "float32"), "n", "fp32", SOURCE_SETS
    yield "fit-nearest-u8", sidecar_of("fit", "nearest", "uint8", "imagenet", "rgb"), "n", "fp32", SOURCE_SETS
    yield "fit-nearest-f32", sidecar_of("fit", "nearest", "float32"), "n", "fp32", SOURCE_SETS
    yield "letterbox-cubic-u8", sidecar_of("letterbox", "cubic", "uint8"), "n", "fp32", SOURCE_SETS
    yield "affine_crop-cubic-u8-bgr", sidecar_of("affine_crop", "cubic", "uint8", "imagenet"), "m", "fp32", SOURCE_SETS
    yield "none-imagenet-rgb", sidecar_of("none", None, None, "imagenet", "rgb"), "n", "fp32", {k: v for k, v in SOURCE_SETS.items() if "mixed" not in k}
    yield "none-imagenet-rgb-fp16out", sidecar_of("none", None, None, "imagenet", "rgb"), "n", "fp16", {"1x1280x720": [(1280, 720)]}


def stats(a, b):
    d = np.abs(a.astype(np.float64) - b.astype(np.float64))
    return {"max_abs": float(d.max()), "share_differ": float((d > 0).mean())}


def run_one(name, sidecar, size, precision, sources, batch, profile=None):
    spec = sidecar.input
    index = index_of(sources, batch)
    rois = rois_for(sources, index) if spec.resize.method == "affine_crop" else [None] * batch
    graph = build_preprocess_graph(sidecar, size, precision, sources, batch)
    onnx.checker.check_model(graph)
    data = graph.SerializeToString()
    images = [synth(w, h, 1000 * i + w) for i, (w, h) in enumerate(sources)]
    feeds = {f"frame_{i}": im for i, im in enumerate(images)} | {"index": np.array(index, np.int64)}
    if spec.resize.method == "affine_crop":
        feeds["theta"] = affine_crop_theta(sidecar, size, sources, rois)
    row = {"config": name, "precision": precision, "sources": sources, "batch": batch, "index": index, "nodes": len(graph.graph.node)}
    t = time.perf_counter()
    dml = session(data, DML, profile_prefix=profile)
    row["dml_providers"] = dml.get_providers()
    row["placement"] = assignment(dml)
    d_tensor, d_pixels = dml.run(["tensor", "pixels"], feeds)
    if profile:
        row["profile"] = profile_providers(dml.end_profiling())
    c_tensor, c_pixels = session(data, CPU).run(["tensor", "pixels"], feeds)
    row["dml_vs_cpuep"] = {"pixels": stats(d_pixels, c_pixels), "tensor": stats(d_tensor, c_tensor)}
    compute = str(spec.resize.compute_dtype or "uint8")
    worst = {"dml": 0.0, "cpuep": 0.0}
    within = {"dml": True, "cpuep": True}
    differ = {"dml": [], "cpuep": []}
    tens = []
    for k, (slot, roi) in enumerate(zip(index, rois)):  # noqa: B905
        ref, _ = resize_image(images[slot], spec.resize, sidecar.size(size).target_size, spec.color_format, roi)
        ref = (ref[..., ::-1] if spec.color_format == "rgb" else ref).transpose(2, 0, 1)
        for tag, px in (("dml", d_pixels[k]), ("cpuep", c_pixels[k])):
            diff, ok = within_resize_limit(ref, px, compute)
            worst[tag] = max(worst[tag], diff)
            within[tag] &= ok
            differ[tag].append(float((np.abs(px.astype(np.float64) - ref.astype(np.float64)) > 0).mean()))
        expected, _ = preprocess_image(images[slot], sidecar, size, precision, roi)
        assert d_tensor[k].shape == expected.shape and d_tensor[k].dtype == expected.dtype, (d_tensor.shape, d_tensor.dtype, expected.shape, expected.dtype)  # noqa: S101
        tens.append(stats(d_tensor[k], expected))
    row["vs_reference"] = {tag: {"within_resize_limit": within[tag], "max_abs": worst[tag], "share_differ": float(np.mean(differ[tag]))} for tag in worst}
    row["dml_tensor_vs_preprocess_image"] = {"max_abs": max(s["max_abs"] for s in tens), "share_differ": float(np.mean([s["share_differ"] for s in tens]))}
    row["dtype"] = str(d_tensor.dtype)
    row["seconds"] = round(time.perf_counter() - t, 2)
    return row


def main():
    rows = []
    profile_dir = RESULTS / "profiles"
    profile_dir.mkdir(parents=True, exist_ok=True)
    for name, sidecar, size, precision, source_sets in configs():
        for set_name, sources in source_sets.items():
            for batch in (1, 3):
                profile = str(profile_dir / f"{name}_{set_name}_b{batch}") if batch == 3 else None
                try:
                    row = run_one(name, sidecar, size, precision, sources, batch, profile)
                except Exception as error:  # record the exact text
                    row = {"config": name, "sources": sources, "batch": batch, "error": f"{type(error).__name__}: {error}", "trace": traceback.format_exc()}
                row["set"] = set_name
                rows.append(row)
                if "error" in row:
                    print(f"{name:30} {set_name:16} b{batch} ERROR {row['error'][:300]}", flush=True)
                else:
                    p = row["placement"]
                    print(f"{name:30} {set_name:16} b{batch} eps={p['nodes_by_ep']} cpu_ops={p['cpu_op_types']} "
                          f"dml~cpuep px={row['dml_vs_cpuep']['pixels']['max_abs']:.4g}/{row['dml_vs_cpuep']['pixels']['share_differ']:.2e} "
                          f"ref dml={row['vs_reference']['dml']['max_abs']:.4g} ok={row['vs_reference']['dml']['within_resize_limit']} "
                          f"cpuep={row['vs_reference']['cpuep']['max_abs']:.4g} ok={row['vs_reference']['cpuep']['within_resize_limit']} "
                          f"tensor~pre={row['dml_tensor_vs_preprocess_image']['max_abs']:.4g} {row['seconds']}s", flush=True)
                dump("ab.json", rows)
    for f in glob.glob(str(profile_dir / "*.json")):  # keep the parsed summary only; the raw profiles are large
        if os.path.getsize(f) > 2_000_000:
            os.remove(f)
    print("done", len(rows), "errors", sum("error" in r for r in rows))


if __name__ == "__main__":
    sys.exit(main())
