"""Environment probe of the DirectML trial: versions, providers, EP devices and DLLs of ONNX Runtime.

Evidence of ADR-C75N, for the DirectML trial of 2026-11-18 that ADR-W4NW cites. Run it with
`sh run.sh <file> <timeout_seconds> [args]` (common.py gives the layout). It has no local path; the logic did
not change. No test runs it.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import sys, os, glob, json  # noqa: E401, F401
import onnxruntime as ort, onnx, numpy as np, cv2  # noqa: E401
print("python", sys.version)
print("ort", ort.__version__, ort.__file__)
print("onnx", onnx.__version__, "numpy", np.__version__, "cv2", cv2.__version__)
print("providers", ort.get_available_providers())
print("has assignment info", hasattr(ort.InferenceSession, "get_provider_graph_assignment_info"))
try:
    for d in ort.get_ep_devices():
        print("epdev", d.ep_name, d.device.type, d.device.vendor, d.device.device_id, dict(d.device.metadata), dict(d.ep_options), dict(d.ep_metadata))
except Exception as e:
    print("get_ep_devices err", repr(e))
cap = os.path.dirname(ort.__file__)
for f in glob.glob(os.path.join(cap, "capi", "*.dll")):
    print("dll", f, os.path.getsize(f))
import skellytracker  # noqa: E402
print("skellytracker from", skellytracker.__file__)
from skellytracker.core.detectors.processing.pre import graph  # noqa: E402, F401
print("graph import ok")
