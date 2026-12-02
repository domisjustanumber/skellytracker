"""Timing of scenarios (f) CPU: EXIF insert + cv2.imdecode, (g) GPU: EXIF insert + nvJPEG. Memory only.

Evidence of ADR-C75N, for the study of 2026-11-17 of how to turn a JPEG frame (skellyspecs ADR-P245).
A cleanup on 2026-12-02 replaced the local frame folder with a command-line argument. The logic did not change.
No test runs it. It ran in a checkout of the branch dom/native-jpeg of 2026-11-17 (nvImageCodec 0.10.0,
cuda-cu13 0.3.0, trt-rtx-cu13), through run_gated.sh.
FRAMES: a folder of camera JPEG frames named <camera>_<W>x<H>_<median|max>.jpg. The run used 84 frames of four
USB camera models from a local folder of the skellycam checkout, not in git. The frames are read in place only.
Usage: bench_exif.py cpu|gpu FRAMES. It made the EXIF cost of ADR-P245.
graphs_a50c7591.py is not here. Get the byte-equal file with
`git show 2635a03e:specs/model-sidecar/decisions/scripts/gpu_preprocess_graphs.py > graphs_a50c7591.py`
next to this file, and do not commit the copy.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import cv2
import numpy as np

import bench
import exif
from bench import SETS, bench as run, env_line, load, report

bench.MY_PID = os.getpid()
part = sys.argv[1]
imdecode = lambda b: cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)  # noqa: E731
print(f"start {env_line()}")
if part == "gpu":
    from graphs_a50c7591 import DeviceDecoder, load_cudart
    dd = DeviceDecoder(load_cudart(None))
for label, (cam, size) in SETS.items():
    jpegs = load(cam, size)
    src = jpegs[0]
    print(f"\n== {part.upper()} EXIF {label}  {env_line()}", flush=True)
    if part == "cpu":
        report("EXIF insert after SOI (1 frame)", run(lambda: exif.insert_soi(src, 6)))  # noqa: B023
        report("imdecode untagged", run(lambda: imdecode(src)))  # noqa: B023
        for o in (1, 3, 6, 8):
            t = exif.insert_soi(src, o)
            report(f"imdecode tag {o}", run(lambda: imdecode(t)))  # noqa: B023
            report(f"(f) insert + imdecode tag {o}, 1 frame", run(lambda: imdecode(exif.insert_soi(src, o))))  # noqa: B023
            report(f"(f) batch3: 3x (insert + imdecode) tag {o}", run(lambda: [imdecode(exif.insert_soi(j, o)) for j in jpegs], iters=100))  # noqa: B023
    else:
        report("nvJPEG untagged 1 frame", run(lambda: dd.decode([src])))  # noqa: B023
        report("nvJPEG untagged batch3", run(lambda: dd.decode(jpegs)))  # noqa: B023
        for o in (1, 3, 6, 8):
            t = exif.insert_soi(src, o)
            t3 = [exif.insert_soi(j, o) for j in jpegs]
            report(f"nvJPEG tag {o}, 1 frame", run(lambda: dd.decode([t])))  # noqa: B023
            report(f"nvJPEG tag {o}, batch3", run(lambda: dd.decode(t3)))  # noqa: B023
            report(f"(g) insert + nvJPEG tag {o}, 1 frame", run(lambda: dd.decode([exif.insert_soi(src, o)])))  # noqa: B023
            report(f"(g) batch3: 3x insert + nvJPEG tag {o}", run(lambda: dd.decode([exif.insert_soi(j, o) for j in jpegs])))  # noqa: B023
        mixed = (1, 6, 8)
        report(f"(g) batch3 mixed tags {mixed}: insert + nvJPEG", run(lambda: dd.decode([exif.insert_soi(j, o) for j, o in zip(jpegs, mixed)])))  # noqa: B023, B905
print(f"end {env_line()}")
