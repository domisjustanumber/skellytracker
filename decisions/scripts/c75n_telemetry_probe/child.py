"""One child of the telemetry study: register the pack, run a small session N times, sleep, record telemetry_state(), exit.

Evidence of ADR-C75N, for ADR-C9ME (the minimal reproducer, --sleep 15) and for the in-process cells of ADR-BZ7X.
It ran on 2026-11-19 to 2026-11-21 under drive.py, in the OLD or NEW environment of drive.py (it uses the API of
skellytracker of that date). It has no local path; the logic did not change. No test runs it. Run it through drive.py.

usage: child.py --ep cuda|cpu --iters N --sleep S --switch none|inproc-before|inproc-after-import
  none                  the driver sets or unsets ORT_DISABLE_TELEMETRY in the environment before Python starts
  inproc-before         os.environ["ORT_DISABLE_TELEMETRY"] = "1" before any import of skellytracker or onnxruntime
  inproc-after-import   the same write after `import onnxruntime`, before the EP library registers
The `last_used` write of registration to the EP store is dropped (no write to the store).
Output lines: SWITCH, LOADED, RAN, STATE <json>, LAST t=<time>.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import os
import sys

SWITCH = sys.argv[sys.argv.index("--switch") + 1] if "--switch" in sys.argv else "none"
if SWITCH == "inproc-before":
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    print(f"SWITCH inproc-before ort_loaded={'onnxruntime' in sys.modules}", flush=True)

import argparse  # noqa: E402
import ctypes  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import telemetry_probe  # noqa: E402

PLUGIN = "onnxruntime_providers_cuda.dll"


def plugin_pack():
    """The pack folder of the loaded CUDA plugin, relative to the EP store (no absolute path)."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetModuleHandleW.restype = ctypes.c_void_p
    k32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    h = k32.GetModuleHandleW(PLUGIN)
    if not h:
        return None
    buf = ctypes.create_unicode_buffer(1024)
    k32.GetModuleFileNameW(ctypes.c_void_p(h), buf, 1024)
    parts = buf.value.replace("\\", "/").split("/")
    return "/".join(parts[parts.index("eps") + 1:parts.index("eps") + 3]) if "eps" in parts else "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ep", default="cuda")
    ap.add_argument("--iters", type=int, default=20)
    ap.add_argument("--sleep", type=float, default=0.0)
    ap.add_argument("--switch", default="none")
    a = ap.parse_args()
    from mini_graphs import graph, model_graph  # the graphs of exit_hang/mini.py, 2 cameras at 720p
    from skellytracker.core.eps import session as eps_session, store

    real_write = store.write_json
    store.write_json = lambda path, value, *args, **kw: None if os.path.basename(str(path)) == "verdicts.json" else real_write(path, value, *args, **kw)
    if a.switch == "inproc-after-import":
        import onnxruntime  # noqa: F401

        os.environ["ORT_DISABLE_TELEMETRY"] = "1"
        print(f"SWITCH inproc-after-import ort_loaded={'onnxruntime' in sys.modules} plugin_loaded={plugin_pack()}", flush=True)
    h, w, cams = 720, 1280, 2
    pre, report = eps_session.build_session(graph(h, w, cams), execution_provider=a.ep)
    mod, _ = eps_session.build_session(model_graph(h, w, cams), execution_provider=a.ep)
    import onnxruntime

    print(f"LOADED ort={onnxruntime.__version__} plugin={plugin_pack()} providers={pre.get_providers()[0]}", flush=True)
    dev, kind = report.ep_device_id, ("cpu" if a.ep == "cpu" else "cuda")
    rng = np.random.default_rng(1)
    host = [rng.integers(0, 255, (h, w, 3), np.uint8) for _ in range(cams)]
    t = time.perf_counter()
    for _ in range(a.iters):
        frames = [eps_session.upload_frame(img, dev, kind) for img in host]
        bound = pre.io_binding()
        for i, f in enumerate(frames):
            bound.bind_ortvalue_input(f"frame_{i}", f)
        bound.bind_output("tensor", kind, int(dev or 0))
        pre.run_with_iobinding(bound)
        bound.synchronize_outputs()
        eps_session.run_bound(mod, "tensor", ["out"], bound.get_outputs()[0])
    print(f"RAN {a.iters} iters in {time.perf_counter() - t:.2f}s", flush=True)
    time.sleep(a.sleep)
    print("STATE " + json.dumps(telemetry_probe.telemetry_state()), flush=True)
    print(f"LAST t={time.time():.3f}", flush=True)


if __name__ == "__main__":
    main()
