"""Download the ONNX files of the two built-in ONNX pipelines from `prod`, for decision entry BSP7.

Run it in a new clone of the repository, which holds no ONNX file, with the environment of the
main checkout:

    PYTHONPATH=<clone> uv run --project <main checkout> --no-sync python -B \
        decisions/scripts/bsp7_l256_measurements/download_run.py OUT

OUT is a folder outside the repository. It becomes the model cache of the run
(`SKELLYTRACKER_MODEL_CACHE`), so the run writes nothing to the download folder of the user. The
run makes the download plan of each pipeline, downloads it, checks the SHA-256 of each file, and
runs one test frame of `certify()` on the CPU EP. It uses the network: the user of this script
accepts the download when the user starts the script.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

PIPELINES = ("yolox-rtmw-wholebody@skellytracker", "yolox-rtmw-wholebody-high-res@skellytracker")


def check(condition: object, message: str) -> None:
    if not condition:
        raise SystemExit(f"check failed: {message}")


def main() -> None:
    os.environ["SKELLYTRACKER_MODEL_CACHE"] = str(Path(sys.argv[1]).resolve())
    import cv2
    import numpy as np

    from skellytracker.certification import certify_frames
    from skellytracker.core.detectors import catalog, download_models
    from skellytracker.core.pipelines import Frame, get_pipeline, load_pipeline, plan_pipeline_download, start_pipeline

    check(not list(catalog.PACKAGE_SIDECAR_ROOT.rglob("*.onnx")), "run this script in a clone with no ONNX file")
    image = cv2.imdecode(np.frombuffer(certify_frames()[0], np.uint8), cv2.IMREAD_COLOR)
    for key in PIPELINES:
        check(not get_pipeline(key).available, "not get_pipeline(key).available")
        plan = plan_pipeline_download(key)
        check(plan.no_address == () and plan.total_bytes == sum(item.bytes for item in plan.items), "plan.no_address == () and plan.total_bytes == sum(item.bytes for item ")
        started = time.monotonic()
        files = download_models(plan)
        seconds = time.monotonic() - started
        for item, path in zip(plan.items, files, strict=True):
            check(path == item.path and path.stat().st_size == item.bytes, "path == item.path and path.stat().st_size == item.bytes")
            check(hashlib.sha256(path.read_bytes()).hexdigest() == item.sha256, "hashlib.sha256(path.read_bytes()).hexdigest() == item.sha256")
        check(get_pipeline(key).available and plan_pipeline_download(key).items == (), "get_pipeline(key).available and plan_pipeline_download(key).items == (")
        with start_pipeline(load_pipeline(key), camera_ids=[0], running_mode="image", execution_provider="cpu") as run:
            result = run.process(Frame(image, 0))
            sizes = {name: model["size"] for name, model in run.models.items()}
        points = result["wholebody"]
        print(json.dumps({"pipeline": key, "files": [[item.filename, item.bytes] for item in plan.items], "hosts": list(plan.hosts),
                          "total_bytes": plan.total_bytes, "seconds": round(seconds, 1), "sizes": sizes,
                          "present": points.present.tolist(), "points_over_0_4": int((points.score[0] > 0.4).sum())}))


if __name__ == "__main__":
    main()
