"""Check C: the preprocess output stays in DML memory and is bound as the input of a second DML session.

Mirrors upload_frame / run_preprocess / run_bound of skellytracker/core/eps/session.py (dom/native-jpeg) with
device_type "dml". Writes results/c.json. Usage: check_c.py [loops]

Evidence of ADR-C75N, for the DirectML trial of 2026-11-18 that ADR-W4NW cites. Run it with
`sh run.sh <file> <timeout_seconds> [args]` (common.py gives the layout). It has no local path; the logic did
not change. No test runs it.
It made the 0 of 1000 unequal loops of the trial bullet of ADR-W4NW (results/c.json).
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
from __future__ import annotations

import sys
import time
import traceback

import numpy as np
import onnx  # noqa: F401
import onnxruntime as ort
from onnx import TensorProto, helper as oh, numpy_helper

from common import DML, DML_DEVICE, ZOO_MODELS, dump, far_corner_rois, rois_of, session, shipped, synth
from skellytracker.core.detectors.processing.pre.graph import affine_crop_theta, build_preprocess_graph

LOOPS = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
OUT: dict = {"ort": ort.__version__, "device_id": DML_DEVICE, "steps": {}}


def record(step, fn):
    try:
        value = fn()
        OUT["steps"][step] = {"ok": True, "value": value}
        print(f"[ok] {step}: {value}", flush=True)
        return value
    except Exception as error:
        OUT["steps"][step] = {"ok": False, "error": f"{type(error).__name__}: {error}", "trace": traceback.format_exc()}
        print(f"[FAIL] {step}: {type(error).__name__}: {error}", flush=True)
        return None
    finally:
        dump("c.json", OUT)


def upload(image):  # upload_frame with device_type "dml"
    return ort.OrtValue.ortvalue_from_numpy(np.ascontiguousarray(image), "dml", DML_DEVICE)


def run_preprocess(pre, frames, index, theta, sync):  # run_preprocess with device_type "dml"
    bound = pre.io_binding()
    for slot, frame in enumerate(frames):
        bound.bind_ortvalue_input(f"frame_{slot}", frame)
    bound.bind_cpu_input("index", np.ascontiguousarray(index, np.int64))
    if theta is not None:
        bound.bind_cpu_input("theta", np.ascontiguousarray(theta, np.float32))
    bound.bind_output("tensor", "dml", DML_DEVICE)
    pre.run_with_iobinding(bound)
    if sync:
        bound.synchronize_outputs()
    return bound.get_outputs()[0]


def run_bound(model, input_name, tensor, sync):  # run_bound
    bound = model.io_binding()
    bound.bind_ortvalue_input(input_name, tensor)
    if sync:
        bound.synchronize_inputs()
    for out in model.get_outputs():
        bound.bind_output(out.name)
    model.run_with_iobinding(bound)
    return bound.copy_outputs_to_cpu()


def tiny_models(shape):
    """Identity and a 3x3 Conv (3 -> 4 channels) with fixed weights, float32, the fixed input shape."""
    x = oh.make_tensor_value_info("input", TensorProto.FLOAT, shape)
    ident = oh.make_model(oh.make_graph([oh.make_node("Identity", ["input"], ["out"])], "ident", [x],
                                        [oh.make_tensor_value_info("out", TensorProto.FLOAT, shape)]), opset_imports=[oh.make_opsetid("", 17)])
    w = numpy_helper.from_array(np.random.default_rng(7).normal(0, 0.1, (4, 3, 3, 3)).astype(np.float32), "w")
    conv = oh.make_model(oh.make_graph([oh.make_node("Conv", ["input", "w"], ["out"], pads=[1, 1, 1, 1])], "conv", [x],
                                       [oh.make_tensor_value_info("out", TensorProto.FLOAT, [shape[0], 4, shape[2], shape[3]])], [w]),
                         opset_imports=[oh.make_opsetid("", 17)])
    for m in (ident, conv):
        m.ir_version = 9
    return {"identity": ident.SerializeToString(), "conv3x3": conv.SerializeToString()}


def pipelines():
    """(name, sidecar, size, sources, index, rois, models): yolox letterbox on 3 slots of 1280x720; rtmw affine_crop on 1920x1080."""
    yolox = shipped("yolox")
    src = [(1280, 720)] * 3
    models = tiny_models([3, 3, 416, 416]) | {
        "yolox-person-n_b3_fp32": str(ZOO_MODELS / "object_detectors/yolox-person/yolox-person-n_b3_fp32.onnx"),
        "yolox-person-n_b3_fp16": str(ZOO_MODELS / "object_detectors/yolox-person/yolox-person-n_b3_fp16.onnx")}
    yield "yolox-letterbox", yolox, "n", src, [0, 1, 2], None, models
    rtmw = shipped("rtmw")
    w, h = 1920, 1080
    yield ("rtmw-affine_crop", rtmw, "m", [(w, h)], [0, 0, 0], [rois_of(w, h)[0], far_corner_rois(w, h)[0], far_corner_rois(w, h)[2]],
           {"rtmw-wholebody133-m_b3_fp32": str(ZOO_MODELS / "keypoint_detectors/rtmw/wholebody133/rtmw-wholebody133-m_b3_fp32.onnx")})


def frames_for(sources, seed):
    return [synth(w, h, seed * 10 + i) for i, (w, h) in enumerate(sources)]


def main():
    f = synth(1280, 720, 1)
    ov = record("C1 upload ortvalue_from_numpy('dml')", lambda: {"device_name": upload(f).device_name(), "shape": upload(f).shape(),  # noqa: F841
                                                                 "element_type": upload(f).data_type()})
    record("C1 upload round trip numpy() equal", lambda: bool(np.array_equal(upload(f).numpy(), f)))
    loops = {}
    for pname, sidecar, size, sources, index, rois, models in pipelines():
        graph = build_preprocess_graph(sidecar, size, "fp32", sources, len(index)).SerializeToString()
        theta = affine_crop_theta(sidecar, size, sources, rois) if rois else None
        pre = session(graph, DML)
        fr = frames_for(sources, 0)
        host_feeds = {f"frame_{i}": x for i, x in enumerate(fr)} | {"index": np.array(index, np.int64)} | ({"theta": theta} if theta is not None else {})
        host_tensor = pre.run(["tensor"], host_feeds)[0]
        t = record(f"C2 {pname} graph with bind_output('tensor','dml')", lambda: run_preprocess(pre, [upload(x) for x in fr], index, theta, True))  # noqa: B023
        if t is None:
            continue
        record(f"C2 {pname} bound tensor device / equal to host run",
               lambda: {"device_name": t.device_name(), "shape": t.shape(), "type": t.data_type(), "equal_host": bool(np.array_equal(t.numpy(), host_tensor))})  # noqa: B023
        for mname, model_src in models.items():
            try:
                model = session(model_src, DML)
            except Exception as error:
                OUT["steps"][f"C3 {pname}->{mname} session"] = {"ok": False, "error": f"{type(error).__name__}: {error}"}
                print("[FAIL] session", mname, error, flush=True)
                continue
            inp = model.get_inputs()[0]
            OUT["steps"][f"C3 {pname}->{mname} model input"] = {"ok": True, "value": {"name": inp.name, "type": inp.type, "shape": inp.shape,
                                                                                     "providers": model.get_providers()}}
            if inp.type != "tensor(float)":
                print("skip", mname, "input type", inp.type)
                continue
            ok = record(f"C3/C4 {pname}->{mname} bound == host route",
                        lambda: all(np.array_equal(a, b) for a, b in zip(run_bound(model, inp.name, t, True), model.run(None, {inp.name: host_tensor}))))  # noqa: B023, B905
            if not ok:
                continue
            for sync in (True, False):
                key = f"{pname}->{mname} sync={sync}"
                n = LOOPS if "fp16" not in mname else max(1, LOOPS // 5)
                first, mismatches, start = None, 0, time.perf_counter()
                try:
                    for i in range(n):
                        fr = frames_for(sources, 1000 + i)
                        tensor = run_preprocess(pre, [upload(x) for x in fr], index, theta, sync)
                        got = run_bound(model, inp.name, tensor, sync)
                        feeds = {f"frame_{j}": x for j, x in enumerate(fr)} | {"index": np.array(index, np.int64)} | ({"theta": theta} if theta is not None else {})
                        want = model.run(None, {inp.name: pre.run(["tensor"], feeds)[0]})
                        if not all(np.array_equal(a, b) for a, b in zip(got, want)):  # noqa: B905
                            mismatches += 1
                            if first is None:
                                first = {"iteration": i, "max_abs": [float(np.abs(a.astype(np.float64) - b).max()) for a, b in zip(got, want)]}  # noqa: B905
                    loops[key] = {"iterations": n, "mismatches": mismatches, "first_mismatch": first, "seconds": round(time.perf_counter() - start, 1)}
                except Exception as error:
                    loops[key] = {"error": f"{type(error).__name__}: {error}", "trace": traceback.format_exc()}
                print("[loop]", key, loops[key], flush=True)
                OUT["loops"] = loops
                dump("c.json", OUT)
    print("done")


if __name__ == "__main__":
    main()
