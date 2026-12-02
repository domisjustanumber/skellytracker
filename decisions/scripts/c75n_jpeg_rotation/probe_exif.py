"""EXIF Orientation correctness: positions, values, decoders, batch with mixed tags, existing EXIF. Memory only.

Evidence of ADR-C75N, for the study of 2026-11-17 of how to turn a JPEG frame (skellyspecs ADR-P245).
A cleanup on 2026-12-02 replaced the local frame folder with a command-line argument. The logic did not change.
No test runs it. It ran in a checkout of the branch dom/native-jpeg of 2026-11-17 (nvImageCodec 0.10.0,
cuda-cu13 0.3.0, trt-rtx-cu13), through run_gated.sh.
FRAMES: a folder of camera JPEG frames named <camera>_<W>x<H>_<median|max>.jpg. The run used 84 frames of four
USB camera models from a local folder of the skellycam checkout, not in git. The frames are read in place only.
Usage: probe_exif.py FRAMES. It made the two-segment result of ADR-P245.
graphs_a50c7591.py is not here. Get the byte-equal file with
`git show 2635a03e:specs/model-sidecar/decisions/scripts/gpu_preprocess_graphs.py > graphs_a50c7591.py`
next to this file, and do not commit the copy.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import cv2
import numpy as np
from nvidia import nvimgcodec

import exif
from graphs_a50c7591 import DeviceDecoder, load_cudart

FRAMES = Path(sys.argv[1])  # the frame folder: a command-line argument
CV = {3: cv2.ROTATE_180, 6: cv2.ROTATE_90_CLOCKWISE, 8: cv2.ROTATE_90_COUNTERCLOCKWISE}

# 8. existing APP1/Exif in the 84 files
cnt, total = Counter(), Counter()
for p in sorted(FRAMES.glob("*.jpg")):
    b = p.read_bytes()
    cam = p.name.split("_")[0]
    total[cam] += 1
    segs = [(m, b[s + 4:s + 10]) for m, s, e in exif.segment_offsets(b)]
    if any(m == 0xE1 and pay.startswith(b"Exif") for m, pay in segs):
        cnt[cam] += 1
print("files with an APP1/Exif segment per camera:", {c: f"{cnt[c]}/{total[c]}" for c in total})

cudart = load_cudart(None)
nv_def = DeviceDecoder(cudart)
nv_gpu = DeviceDecoder(cudart)
nv_gpu.decoder = nvimgcodec.Decoder(backends=[nvimgcodec.Backend(nvimgcodec.BackendKind.GPU_ONLY),
                                              nvimgcodec.Backend(nvimgcodec.BackendKind.HYBRID_CPU_GPU)])
print("DecodeParams default apply_exif_orientation:", nvimgcodec.DecodeParams().apply_exif_orientation)


def cvd(b):
    return cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)


def nvd(dec, b):
    img = dec.decode([b])[0]
    return np.ascontiguousarray(np.asarray(img.cpu())[..., ::-1]), img


def d(a, b):
    if a.shape != b.shape:
        return f"shape {a.shape[:2]} vs {b.shape[:2]}"
    return f"max {np.abs(a.astype(np.int16) - b.astype(np.int16)).max()}"


NAMES = ["C922_1280x720_median", "C922_1920x1080_median", "KiyoPro_1280x720_median", "KiyoPro_1920x1080_median",
         "generic_1280x720_median", "C930e_424x240_median", "C930e_480x270_median", "C922_160x90_median", "KiyoPro_640x360_median"]
for name in NAMES:
    src = (FRAMES / f"{name}.jpg").read_bytes()
    first = [hex(m) for m, s, e in exif.segment_offsets(src)][:3]
    print(f"\n=== {name} (first segments {first})")
    ref = {"cv2": cvd(src), "nv": nvd(nv_def, src)[0], "nvGPU": nvd(nv_gpu, src)[0]}
    print(f"  untagged: cv2 vs nvGPU {d(ref['cv2'], ref['nvGPU'])}")
    for where in ("soi", "app0", "sos"):
        for o in (1, 3, 6, 8):
            b = exif.insert(src, exif.SEGS[o], where)
            outs = {"cv2": cvd(b), "nv": nvd(nv_def, b)[0]}
            g, img = nvd(nv_gpu, b)
            outs["nvGPU"] = g
            parts = []
            for k, v in outs.items():
                want = ref[k] if o == 1 else cv2.rotate(ref[k], CV[o])
                parts.append(f"{k} {v.shape[1]}x{v.shape[0]} vs rotate(decode) {d(v, want)}")
            parts.append(f"cv2 vs nvGPU {d(outs['cv2'], outs['nvGPU'])}")
            parts.append(f"buffer {img.buffer_kind}")
            print(f"  {where:>4} O={o} ({exif.TO_CV.get(o, 'none')}): " + "; ".join(parts))

# 5. batch with mixed orientations, same stored size
for cam in ("C922", "KiyoPro"):
    js = [(FRAMES / f"{cam}_1280x720_{k}.jpg").read_bytes() for k in ("median", "max", "median")]
    tags = (1, 6, 8)
    tagged = [exif.insert_soi(j, o) for j, o in zip(js, tags)]  # noqa: B905
    for label, dec in (("nv default", nv_def), ("nvGPU", nv_gpu)):
        imgs = dec.decode(tagged)
        res = []
        for img, j, o in zip(imgs, js, tags):  # noqa: B905
            got = np.asarray(img.cpu())
            base = np.asarray(dec.decode([j])[0].cpu())
            want = base if o == 1 else cv2.rotate(base, CV[o])
            res.append(f"O={o} {got.shape[1]}x{got.shape[0]} {d(got, want)} {img.buffer_kind}")
        print(f"batch {cam} 1280x720 tags {tags} {label}: " + " | ".join(res))

# limit: two EXIF segments (6 then 3), and an Orientation tag on a frame that already has an Exif APP1 (synthetic)
src = (FRAMES / "C922_1280x720_median.jpg").read_bytes()
two = exif.insert(exif.insert_soi(src, 3), exif.SEGS[6], "soi")  # order: APP1(6), APP1(3)
c, n = cvd(two), nvd(nv_gpu, two)[0]
r = {o: cv2.rotate(cvd(src), CV[o]) for o in (3, 6)}
rn = {o: cv2.rotate(nvd(nv_gpu, src)[0], CV[o]) for o in (3, 6)}
print(f"\ntwo APP1 (6 first, 3 second): cv2 {c.shape[1]}x{c.shape[0]} == O6 {d(c, r[6])}, == O3 {d(c, r[3])}; "
      f"nvGPU {n.shape[1]}x{n.shape[0]} == O6 {d(n, rn[6])}, == O3 {d(n, rn[3])}")
# opt-out flags
b6 = exif.insert_soi(src, 6)
ign = cv2.imdecode(np.frombuffer(b6, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
noexif = nv_gpu.decoder.decode([b6], params=nvimgcodec.DecodeParams(apply_exif_orientation=False), cuda_stream=nv_gpu.stream.value)
cudart.cudaStreamSynchronize(nv_gpu.stream)
print(f"opt-out: cv2 IGNORE_ORIENTATION {ign.shape[1]}x{ign.shape[0]}; nv apply_exif_orientation=False {noexif[0].shape[1]}x{noexif[0].shape[0]}")
