"""Run `skellytracker.certify()` on a private EP store, for the measurements of decision entry BSP7.

    uv run python -B decisions/scripts/bsp7_l256_measurements/certify_run.py OUT LEVEL RUNS [EP ...]

OUT is a folder outside the repository. LEVEL is `quick` or `full`. Each run gets a new, empty EP
store and a new, empty EP cache in OUT, so a `trt-rtx` session builds its engine in each run. The
installed packs of the EP store of the user are the bundled folder of the run, which is read only:
the run writes nothing to the store of the user. The run writes `OUT/<level>-<n>.json` (the report)
and prints the numbers that the entry uses. With no EP, the run has the default selection.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path


def summary(report: dict) -> dict:
    checks = {check["name"]: check for check in report["checks"]}
    found = {"seconds": report["seconds"], "results": dict(Counter(check["result"] for check in report["checks"])),
             "models": report["details"].get("models"), "skipped": report["details"].get("skipped"), "checks": {}}
    for name, check in checks.items():
        if name.endswith((":video", ":live", ":probe")) or name == "mediapipe:smoke":
            numbers = check.get("numbers") or {}
            keep = ("seconds", "box_iou_min", "keypoint_box_fraction_max", "keypoint_px_max", "ep_ms", "cpu_ms")
            found["checks"][name] = {"result": check["result"], **{key: numbers[key] for key in keep if key in numbers}}
    return found


def check(condition: object, message: str) -> None:
    if not condition:
        raise SystemExit(f"check failed: {message}")


def main() -> None:
    out, level, runs, keys = Path(sys.argv[1]).resolve(), sys.argv[2], int(sys.argv[3]), sys.argv[4:]
    from skellytracker.core.eps import store

    real = store.store_root()  # read before the override
    os.environ[store.BUNDLE_VARIABLE] = str(real)
    import skellytracker

    for run in range(1, runs + 1):
        os.environ[store.STORE_VARIABLE] = str(out / f"store-{level}-{run}")
        os.environ[store.CACHE_VARIABLE] = str(out / f"cache-{level}-{run}")
        check(store.store_root() != real, "store.store_root() != real")
        report = skellytracker.certify(level, execution_providers=keys or None)
        (out / f"{level}-{run}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(json.dumps({"run": run, **summary(report)}))


if __name__ == "__main__":  # `certify()` starts each check in a `spawn` child
    main()
