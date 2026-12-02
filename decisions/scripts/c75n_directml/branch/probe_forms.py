"""Scratch probe (not in git): DML adapter mapping and output-binding forms, through the package build_session.

Evidence of ADR-C75N, for the DirectML evidence of 2026-11-19 that ADR-W4NW cites (package sessions).
It ran in a checkout of the branch dom/native-jpeg of 2026-11-19 with onnxruntime-windowsml 1.30.0; the exact
commit is not recorded. Run it there with `uv run --no-sync python -B <file> [args]`. It has no local path; the
logic did not change. No test runs it.
Usage: probe_forms.py [all|forms|mismatch]. Its output was not kept.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import sys
import traceback  # noqa: F401

import numpy as np
import onnxruntime as ort

from skellytracker.core.detectors.catalog import load_detector_sidecar
from skellytracker.core.detectors.processing.pre.graph import build_preprocess_graph
from skellytracker.core.eps.session import build_session, run_preprocess

which = sys.argv[1] if len(sys.argv) > 1 else "all"
model = load_detector_sidecar("yolox-person@openmmlab-exporter")
graph = build_preprocess_graph(model, "m", "fp32", [(1280, 720)], 1).SerializeToString()
session, report = build_session(graph, execution_provider="directml")
print("report", report.device_key, report.device_name, repr(report.ep_device_id), report.nodes_by_ep)
frame = np.random.default_rng(0).integers(0, 255, (720, 1280, 3), np.uint8)
index = np.array([0], np.int64)
(host,) = session.run(["tensor"], {"frame_0": frame, "index": index})
dev = int(report.ep_device_id)


def step(name, fn):
    try:
        print("[ok]", name, fn(), flush=True)
    except Exception as e:  # noqa: BLE001
        print("[err]", name, type(e).__name__, str(e)[:300], flush=True)


for d in ort.get_ep_devices():
    if d.ep_name == "DmlExecutionProvider":
        m = d.memory_info(ort.OrtDeviceMemoryType.DEFAULT)
        print("epdev", dict(d.ep_options), dict(d.device.metadata).get("Description"), m, [a for a in dir(m) if not a.startswith("_")])

if which in ("all", "forms"):
    def form_a():
        v = run_preprocess(session, [ort.OrtValue.ortvalue_from_numpy(frame, "dml", dev)], index, None, "dml", dev)
        return v.device_name(), bool(np.array_equal(v.numpy(), host))
    step("A bind_output('tensor','dml',id)", form_a)

    def form_b(device_type, vendor=None):
        def run():
            b = session.io_binding()
            b.bind_ortvalue_input("frame_0", ort.OrtValue.ortvalue_from_numpy(frame, "dml", dev))
            b.bind_cpu_input("index", index)
            kw = {} if vendor is None else {"vendor_id": vendor}
            out = ort.OrtValue.ortvalue_from_shape_and_type(list(host.shape), np.float32, device_type, dev, **kw)
            b.bind_ortvalue_output("tensor", out)
            session.run_with_iobinding(b)
            b.synchronize_outputs()
            return out.device_name(), bool(np.array_equal(out.numpy(), host))
        return run
    step("B preallocated dml", form_b("dml"))
    step("B preallocated gpu vendor NVIDIA", form_b("gpu", 0x10DE))
    step("B preallocated gpu vendor AMD", form_b("gpu", ort.OrtDeviceVendorId.AMD))

    def form_c():
        epdev = next(d for d in ort.get_ep_devices() if d.ep_name == "DmlExecutionProvider" and dict(d.ep_options).get("device_id") == str(dev))
        out = ort.OrtValue.ortvalue_from_shape_and_type(list(host.shape), np.float32, memory_info=epdev.memory_info(ort.OrtDeviceMemoryType.DEFAULT))
        b = session.io_binding()
        b.bind_ortvalue_input("frame_0", ort.OrtValue.ortvalue_from_numpy(frame, "dml", dev))
        b.bind_cpu_input("index", index)
        b.bind_ortvalue_output("tensor", out)
        session.run_with_iobinding(b)
        b.synchronize_outputs()
        return out.device_name(), bool(np.array_equal(out.numpy(), host))
    step("C preallocated from ep_device.memory_info", form_c)

if which in ("all", "mismatch"):
    for other in (0, 1, 2):
        def run(other=other):
            v = run_preprocess(session, [ort.OrtValue.ortvalue_from_numpy(frame, "dml", other)], index, None, "dml", other)
            return v.device_name(), bool(np.array_equal(v.numpy(), host))
        step(f"session adapter {dev}, upload and output adapter {other}", run)
print("done", flush=True)
