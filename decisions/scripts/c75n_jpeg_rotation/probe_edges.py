"""Default-mode (no perfect/trim) partial-MCU layout, and DHT/APP0 segment comparison. Memory only.

Evidence of ADR-C75N, for the study of 2026-11-17 of how to turn a JPEG frame (skellyspecs ADR-P245).
A cleanup on 2026-12-02 replaced the local frame folder with a command-line argument. The logic did not change.
No test runs it. It ran in a checkout of the branch dom/native-jpeg of 2026-11-17 (nvImageCodec 0.10.0,
cuda-cu13 0.3.0, trt-rtx-cu13), through run_gated.sh.
FRAMES: a folder of camera JPEG frames named <camera>_<W>x<H>_<median|max>.jpg. The run used 84 frames of four
USB camera models from a local folder of the skellycam checkout, not in git. The frames are read in place only.
Usage: probe_edges.py FRAMES. probe_edges.log of the run: ADR-C75N.
tj.py loads ljt/bin/turbojpeg.dll: the TurboJPEG 3 library of libjpeg-turbo 3.2.1 for Windows x64, from
https://github.com/libjpeg-turbo/libjpeg-turbo/releases (IJG and BSD-3-Clause licences). Do not commit it.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import cv2
import numpy as np

import tj

FRAMES = Path(sys.argv[1])  # the frame folder: a command-line argument
CV_ROT = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
r = tj.Rotator()
dec = lambda b: cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)  # noqa: E731


def segments(jpeg, code):
    out, i = [], 2
    while i < len(jpeg) and jpeg[i + 1] != 0xDA:
        n = int.from_bytes(jpeg[i + 2:i + 4], "big")
        if jpeg[i + 1] == code:
            out.append(jpeg[i + 4:i + 2 + n])
        i += 2 + n
    return out


for name, angles in (("KiyoPro_1920x1080_median", (90, 180)), ("C930e_424x240_median", (180, 270)),
                     ("C930e_480x270_median", (90, 180)), ("C922_160x90_median", (90,))):
    src = (FRAMES / f"{name}.jpg").read_bytes()
    ref0 = dec(src)
    for a in angles:
        out = dec(r.rotate(src, a))
        ref = cv2.rotate(ref0, CV_ROT[a])
        H, W = ref.shape[:2]
        best = None
        for dy in range(0, 17):
            for dx in range(0, 17):
                if dx == dy == 0 or (dx and dy and a != 180):
                    pass
                a_ = out[:H - dy, :W - dx].astype(np.int16)
                b_ = ref[dy:, dx:].astype(np.int16)
                m = np.abs(a_ - b_).max()
                if best is None or m < best[0]:
                    best = (m, dy, dx)
        m, dy, dx = best
        tail_r = np.abs(out[:, W - dx:].astype(np.int16) - ref[:, :dx].astype(np.int16)).max() if dx else None
        print(f"{name} rot{a} default: out[0:{H - dy},0:{W - dx}] == ref[{dy}:,{dx}:] max diff {m}; "
              f"last {dx} cols / {dy} rows of the output are the untransformed edge blocks "
              f"(vs the lost ref strip: max diff {tail_r})")
    t = r.rotate(src, 90)
    print(f"  DHT identical to source: {segments(src, 0xC4) == segments(t, 0xC4)}; source DHT count {len(segments(src, 0xC4))}; "
          f"APP0 source {[s[:5] for s in segments(src, 0xE0)]} out {[s[:5] for s in segments(t, 0xE0)]}")
    o = r.rotate(src, 90, tj.OPTIMIZE)
    print(f"  optimized DHT identical to source: {segments(src, 0xC4) == segments(o, 0xC4)}")
