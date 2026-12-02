"""Scratch run (not in git): built-in pipeline on directml, JPEG + array cameras of mixed sizes, gpu vs cpu preprocess; rough span medians.

Evidence of ADR-C75N, for the DirectML evidence of 2026-11-19 that ADR-W4NW cites (package sessions).
It ran in a checkout of the branch dom/native-jpeg of 2026-11-19 with onnxruntime-windowsml 1.30.0; the exact
commit is not recorded. Run it there with `uv run --no-sync python -B <file> [args]`. It has no local path; the
logic did not change. No test runs it.
Its output was not kept.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import statistics
import cv2
import numpy as np
from skellytracker.core.pipelines import Frame, load_pipeline, start_pipeline
from skellytracker.core.decode.certification import run_jpeg_certification  # noqa: F401 - same import path as the suite

def picture(w, h, seed):
    y, x = np.mgrid[0:h, 0:w]
    img = np.dstack([x * 255 // (w - 1), y * 255 // (h - 1), (x + 3 * y) % 256]).astype(np.uint8)
    img = img + np.random.default_rng(seed).integers(0, 30, img.shape, dtype=np.uint8)
    cv2.rectangle(img, (w // 8, h // 6), (w // 3, h // 2), (30, 200, 90), -1)
    cv2.circle(img, (2 * w // 3, h // 2), min(w, h) // 6, (220, 40, 160), -1)
    return cv2.GaussianBlur(img, (5, 5), 0)

config = load_pipeline("yolox-rtmw-wholebody@skellytracker")
config = config.model_copy(update={"instrumentation": config.instrumentation.model_copy(update={"timing_spans": ["person.preprocess", "wholebody.preprocess", "frame.decode", "frame.upload"]})})
def frames(i):
    size_b = (640, 480) if i < 10 else (800, 600)  # a real size change of camera b at call 10
    return {"a": Frame(cv2.imencode(".jpg", picture(1280, 720, i))[1].tobytes(), i), "b": Frame(picture(*size_b, 100 + i), i, rotation_deg=90 if i % 2 else 0)}
out = {}
for place in ("gpu", "cpu", "auto"):
    events, results = [], []
    with start_pipeline(config, camera_ids=["a", "b"], running_mode="video", execution_provider="directml", preprocess=place, timing_sink=events.append) as run:
        for i in range(30):
            r = run.process_batch(frames(i))
            results.append([np.array(r[c][p].xy if p == "wholebody" else r[c][p].xyxy, np.float64) for c in "ab" for p in ("boxes", "wholebody")])
        warns = [(w.code, w.details.get("reason")) for w in run.warnings]
        provider = {n["id"]: n["stage_providers"]["preprocess"] for n in events[0]["nodes"] if n.get("stage_providers")}
    spans = {}
    for e in events[1:]:
        if "span" in e:
            spans.setdefault(f"{e['node_id']}.{e['span']}", []).append((e["end_ns"] - e["start_ns"]) / 1e6)
    out[place] = results
    print(place, "warnings", warns, "providers", provider, "rough medians ms", {k: round(statistics.median(v[5:]), 2) for k, v in spans.items()}, flush=True)
d = 0.0; pres = 0  # noqa: E702
for a, b in zip(out["gpu"], out["cpu"]):  # noqa: B905
    for x, y in zip(a, b):  # noqa: B905
        pres += int(np.count_nonzero(np.isnan(x) != np.isnan(y)))
        m = ~(np.isnan(x) | np.isnan(y))
        d = max(d, float(np.abs(x - y)[m].max(initial=0)))
print("gpu vs cpu: max abs diff px", d, "presence changes", pres, "present boxes", sum(int(np.count_nonzero(~np.isnan(r[0][:, 0]))) + int(np.count_nonzero(~np.isnan(r[2][:, 0]))) for r in out["gpu"]), flush=True)
