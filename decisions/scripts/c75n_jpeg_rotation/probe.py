"""Correctness probe: markers, dimensions, lossless check, partial MCU edges, decoders. Memory only.

Evidence of ADR-C75N, for the study of 2026-11-17 of how to turn a JPEG frame (skellyspecs ADR-P245).
A cleanup on 2026-12-02 replaced the local frame folder with a command-line argument. The logic did not change.
No test runs it. It ran in a checkout of the branch dom/native-jpeg of 2026-11-17 (nvImageCodec 0.10.0,
cuda-cu13 0.3.0, trt-rtx-cu13), through run_gated.sh.
FRAMES: a folder of camera JPEG frames named <camera>_<W>x<H>_<median|max>.jpg. The run used 84 frames of four
USB camera models from a local folder of the skellycam checkout, not in git. The frames are read in place only.
Usage: probe.py FRAMES. probe.log of the run: ADR-C75N.
graphs_a50c7591.py is not here. Get the byte-equal file with
`git show 2635a03e:specs/model-sidecar/decisions/scripts/gpu_preprocess_graphs.py > graphs_a50c7591.py`
next to this file, and do not commit the copy.
tj.py loads ljt/bin/turbojpeg.dll: the TurboJPEG 3 library of libjpeg-turbo 3.2.1 for Windows x64, from
https://github.com/libjpeg-turbo/libjpeg-turbo/releases (IJG and BSD-3-Clause licences). Do not commit it.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from nvidia import nvimgcodec  # noqa: E402

import tj  # noqa: E402
from graphs_a50c7591 import DeviceDecoder, load_cudart  # noqa: E402

FRAMES = Path(sys.argv[1])  # the frame folder: a command-line argument
NAMES = ["C922_1280x720_median", "C922_1920x1080_median", "C930e_1280x720_median", "C930e_1920x1080_median",
         "generic_1280x720_median", "generic_1920x1080_median", "KiyoPro_1280x720_median", "KiyoPro_1920x1080_median",
         "C930e_424x240_median", "C930e_480x270_median", "C922_160x90_median", "KiyoPro_640x360_median"]
CV_ROT = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}

print("nvimgcodec", nvimgcodec.__version__ if hasattr(nvimgcodec, "__version__") else "?")
print("Backend kinds:", [k for k in dir(nvimgcodec.BackendKind) if not k.startswith("_")])
cudart = load_cudart(None)
gpu_any = DeviceDecoder(cudart)
gpu_only = DeviceDecoder(cudart)
gpu_only.decoder = nvimgcodec.Decoder(backends=[nvimgcodec.Backend(nvimgcodec.BackendKind.GPU_ONLY),
                                                nvimgcodec.Backend(nvimgcodec.BackendKind.HYBRID_CPU_GPU)])
strict = DeviceDecoder(cudart)
strict.decoder = nvimgcodec.Decoder(backends=[nvimgcodec.Backend(nvimgcodec.BackendKind.HYBRID_CPU_GPU)])  # GPU_ONLY alone: "Could not create decoder. Code: 7"
cpu_only = nvimgcodec.Decoder(backends=[nvimgcodec.Backend(nvimgcodec.BackendKind.CPU_ONLY)])
r = tj.Rotator()


def gpu_bgr(dec, jpeg):
    try:
        imgs = dec.decode([jpeg])
        if imgs[0] is None:
            return None
        return np.ascontiguousarray(np.asarray(imgs[0].cpu())[..., ::-1])
    except Exception as e:  # noqa: BLE001
        return f"ERR {type(e).__name__}: {e}"


def diff(a, b):
    if isinstance(a, str) or isinstance(b, str) or a is None or b is None:
        return f"n/a ({a if isinstance(a, str) else ''}{b if isinstance(b, str) else ''})"
    if a.shape != b.shape:
        return f"shape {a.shape} vs {b.shape}"
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    return f"max {d.max()} mean {d.mean():.4f} >1: {(d > 1).mean() * 100:.3f}%"


def edge_report(rot_dec, ref, label):
    """Where do rows/cols differ by more than 8 levels: the misplaced or lost edge blocks."""
    if rot_dec.shape != ref.shape:
        return f"{label}: shape {rot_dec.shape[:2]} vs ref {ref.shape[:2]}"
    d = np.abs(rot_dec.astype(np.int16) - ref.astype(np.int16)).max(axis=2)
    bad_rows = np.where(d.max(axis=1) > 8)[0]
    bad_cols = np.where(d.max(axis=0) > 8)[0]
    span = lambda a: f"{a.min()}..{a.max()} ({a.size})" if a.size else "none"  # noqa: E731
    return f"{label}: rows>8 {span(bad_rows)} cols>8 {span(bad_cols)}"


for name in NAMES:
    src = (FRAMES / f"{name}.jpg").read_bytes()
    w, h, ss = r.header(src)
    mk = tj.markers(src)
    print(f"\n=== {name}: {w}x{h} {ss} sampling {mk['sampling']} DRI {mk['dri']} RST {mk['rst']} bytes {len(src)}")
    print(f"  markers {mk['seq']}")
    cv_src = cv2.imdecode(np.frombuffer(src, np.uint8), cv2.IMREAD_COLOR)
    g_src = gpu_bgr(gpu_only, src)
    print(f"  unrotated: cv2 vs nvjpeg(GPU-only) {diff(cv_src, g_src)}")
    for angle in (90, 180, 270):
        ref_cv = cv2.rotate(cv_src, CV_ROT[angle])
        for optname, opt in (("default", 0), ("perfect", tj.PERFECT), ("trim", tj.TRIM)):
            try:
                out = r.rotate(src, angle, opt)
            except RuntimeError as e:
                print(f"  rot{angle} {optname}: REFUSED: {e}")
                continue
            ow, oh, oss = r.header(out)
            omk = tj.markers(out)
            if r.warning:
                print(f"    transform WARNING (output kept): {r.warning}")
            back = r.rotate(out, 360 - angle, opt)
            cv_back = cv2.imdecode(np.frombuffer(back, np.uint8), cv2.IMREAD_COLOR)
            print(f"    round trip rot{angle}+rot{360 - angle} {optname}: decode vs decode(src) {diff(cv_back, cv_src) if cv_back.shape == cv_src.shape else ('shape ' + str(cv_back.shape))}")
            line = (f"  rot{angle} {optname}: {ow}x{oh} {oss} bytes {len(out)} ({len(out) / len(src) * 100:.1f}%) "
                    f"DRI {omk['dri']} RST {omk['rst']} markers {omk['seq']}")
            print(line)
            cv_rot = cv2.imdecode(np.frombuffer(out, np.uint8), cv2.IMREAD_COLOR)
            if optname == "default" or optname == "trim":
                if cv_rot is None:
                    print("    cv2.imdecode: FAILED")
                    continue
                if cv_rot.shape == ref_cv.shape:
                    print(f"    cv2: decode(rotJ) vs rotate(decode) {diff(cv_rot, ref_cv)}; {edge_report(cv_rot, ref_cv, 'edges')}")
                else:
                    # trimmed: compare to the matching sub-rectangle of the reference (trim drops the right/bottom edge of the output? find by search)
                    H, W = cv_rot.shape[:2]
                    best = min(((dy, dx) for dy in range(ref_cv.shape[0] - H + 1) for dx in range(ref_cv.shape[1] - W + 1)),
                               key=lambda p: np.abs(ref_cv[p[0]:p[0] + H, p[1]:p[1] + W].astype(np.int16) - cv_rot).max())
                    sub = ref_cv[best[0]:best[0] + H, best[1]:best[1] + W]
                    print(f"    cv2: trimmed {cv_rot.shape[:2]} matches ref offset (y,x)={best}: {diff(cv_rot, sub)}")
                g_rot = gpu_bgr(gpu_only, out)
                g_strict = gpu_bgr(strict, out)
                print(f"    HYBRID_CPU_GPU backend alone: {'decoded ' + str(g_strict.shape) if isinstance(g_strict, np.ndarray) else g_strict}")
                g_any = gpu_bgr(gpu_any, out)
                if isinstance(g_src, np.ndarray) and isinstance(g_rot, np.ndarray) and g_rot.shape == ref_cv.shape:
                    print(f"    nvjpeg GPU-only: {diff(g_rot, cv2.rotate(g_src, CV_ROT[angle]))}; vs cv2 decode of rotJ {diff(g_rot, cv_rot)}")
                else:
                    print(f"    nvjpeg GPU-only: {g_rot if not isinstance(g_rot, np.ndarray) else g_rot.shape}; default decoder: "
                          f"{g_any if not isinstance(g_any, np.ndarray) else g_any.shape}")
    # restart-marker re-insert option and Huffman optimise, size only
    for rb, op in ((0, tj.OPTIMIZE), (mk["dri"] or 0, 0)):
        if rb == 0 and op == 0:
            continue
        out = r.rotate(src, 90, op, restart_blocks=rb)
        print(f"    cv2 decodes it: {cv2.imdecode(np.frombuffer(out, np.uint8), 1) is not None}; nvjpeg: {isinstance(gpu_bgr(gpu_only, out), np.ndarray)}")
        omk = tj.markers(out)
        print(f"  rot90 opt={op} restart_blocks={rb}: bytes {len(out)} DRI {omk['dri']} RST {omk['rst']}")
