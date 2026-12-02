"""Timing: JPEG-domain rotation vs rotation of the decoded frame, CPU and GPU. Memory only, no image files.

Usage: bench.py cpu|gpu  (run in the skellytracker-native-jpeg env with uv run --no-sync python -B)

Evidence of ADR-C75N, for the study of 2026-11-17 of how to turn a JPEG frame (skellyspecs ADR-P245).
A cleanup on 2026-12-02 replaced the local frame folder with a command-line argument. The logic did not change.
No test runs it. It ran in a checkout of the branch dom/native-jpeg of 2026-11-17 (nvImageCodec 0.10.0,
cuda-cu13 0.3.0, trt-rtx-cu13), through run_gated.sh.
FRAMES: a folder of camera JPEG frames named <camera>_<W>x<H>_<median|max>.jpg. The run used 84 frames of four
USB camera models from a local folder of the skellycam checkout, not in git. The frames are read in place only.
Usage: bench.py cpu|gpu FRAMES [--quick]. bench_cpu.log and bench_gpu.log of the run: ADR-C75N.
graphs_a50c7591.py is not here. Get the byte-equal file with
`git show 2635a03e:specs/model-sidecar/decisions/scripts/gpu_preprocess_graphs.py > graphs_a50c7591.py`
next to this file, and do not commit the copy.
tj.py loads ljt/bin/turbojpeg.dll: the TurboJPEG 3 library of libjpeg-turbo 3.2.1 for Windows x64, from
https://github.com/libjpeg-turbo/libjpeg-turbo/releases (IJG and BSD-3-Clause licences). Do not commit it.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import psutil  # noqa: E402

import tj  # noqa: E402

FRAMES = Path(sys.argv[2])  # the frame folder: a command-line argument
SETS = {  # label: (camera prefix, size) ; batch of 3 = median, max, median
    "422 1280x720 (C922, DRI)": ("C922", "1280x720"),
    "422 1920x1080 (C922, DRI)": ("C922", "1920x1080"),
    "420 1280x720 (KiyoPro)": ("KiyoPro", "1280x720"),
    "420 1920x1080 (KiyoPro)": ("KiyoPro", "1920x1080"),
}
ANGLES = (90, 180, 270)
CV_ROT = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
NP_K = {90: -1, 180: 2, 270: 1}  # np.rot90 k (counterclockwise positive)
ITERS, REPEATS, WARM = (5, 1, 1) if "--quick" in sys.argv else (200, 5, 20)
MY_PID = None


def load(cam, size):
    return [(FRAMES / f"{cam}_{size}_{k}.jpg").read_bytes() for k in ("median", "max", "median")]


def others_on_gpu():
    out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,name", "--format=csv,noheader"],  # noqa: S607
                         capture_output=True, text=True).stdout
    return [l for l in out.splitlines() if "python" in l.lower() and str(MY_PID) not in l]  # noqa: E741


def env_line():
    return f"[cpu {psutil.cpu_percent(interval=0.5):.0f}% | other python on GPU: {len(others_on_gpu())}]"


def bench(fn, iters=ITERS, repeats=REPEATS, warm=WARM):
    for _ in range(warm):
        fn()
    per = []
    for _ in range(repeats):
        t0 = time.perf_counter_ns()
        for _ in range(iters):
            fn()
        per.append((time.perf_counter_ns() - t0) / iters / 1e3)  # us per call
    return per


def fmt(per):
    return f"{statistics.median(per):8.1f} us  [{min(per):.1f}-{max(per):.1f}]"


def report(label, per):
    print(f"    {label:<52s} {fmt(per)}", flush=True)
    return statistics.median(per)


def cpu_part():
    rot = tj.Rotator()
    print(f"cv2 {cv2.__version__} threads {cv2.getNumThreads()}, numpy {np.__version__}, libjpeg-turbo DLL {tj.DLL.name} 3.2.1")
    imdecode = lambda b: cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)  # noqa: E731
    for label, (cam, size) in SETS.items():
        jpegs = load(cam, size)
        src = jpegs[0]
        print(f"\n== CPU {label}  {env_line()}  bytes {len(src)}", flush=True)
        dec_src = report("imdecode unrotated (1 frame)", bench(lambda: imdecode(src)))  # noqa: B023
        img = imdecode(src)
        for a in ANGLES:
            rj = rot.rotate(src, a)
            rjo = rot.rotate(src, a, tj.OPTIMIZE)
            print(f"  rot{a}: out bytes {len(rj)} ({len(rj) / len(src) * 100:.1f}%), optimized {len(rjo)} ({len(rjo) / len(src) * 100:.1f}%)")
            t_rot = report(f"tj3Transform rot{a} (1 frame)", bench(lambda: rot.rotate(src, a)))  # noqa: B023
            t_roto = report(f"tj3Transform rot{a} +OPTIMIZE", bench(lambda: rot.rotate(src, a, tj.OPTIMIZE)))  # noqa: B023, F841
            t_dec = report(f"imdecode rotated JPEG rot{a}", bench(lambda: imdecode(rj)))  # noqa: B023
            t_deco = report(f"imdecode rotated+optimized JPEG rot{a}", bench(lambda: imdecode(rjo)))  # noqa: B023, F841
            t_cvr = report(f"cv2.rotate rot{a} (uint8 BGR)", bench(lambda: cv2.rotate(img, CV_ROT[a])))  # noqa: B023
            report(f"np.rot90+ascontiguousarray rot{a}", bench(lambda: np.ascontiguousarray(np.rot90(img, NP_K[a]))))  # noqa: B023
            print(f"    TOTAL (a) JPEG rotate + imdecode         {t_rot + t_dec:8.1f} us   (b) imdecode + cv2.rotate {dec_src + t_cvr:8.1f} us")
            # batch of 3, sequential on one thread
            ra = [rot.rotate(j, a) for j in jpegs]
            ba = report(f"batch3 (a) 3x (tj rotate + imdecode) rot{a}", bench(lambda: [imdecode(rot.rotate(j, a)) for j in jpegs], iters=100))  # noqa: B023
            bb = report(f"batch3 (b) 3x (imdecode + cv2.rotate) rot{a}", bench(lambda: [cv2.rotate(imdecode(j), CV_ROT[a]) for j in jpegs], iters=100))  # noqa: B023
            del ra, ba, bb
        # GIL: throughput of tj3Transform with 1 vs 3 threads (each thread has its own handle)
        for a in (90,):
            def worker(n, out):
                r = tj.Rotator()
                for _ in range(n):
                    r.rotate(src, a)  # noqa: B023
            for nthreads in (1, 3):
                walls = []
                for _ in range(REPEATS):
                    ts = [threading.Thread(target=worker, args=(ITERS, None)) for _ in range(nthreads)]
                    t0 = time.perf_counter_ns()
                    [t.start() for t in ts]
                    [t.join() for t in ts]
                    walls.append((time.perf_counter_ns() - t0) / (ITERS * nthreads) / 1e3)
                print(f"    GIL test rot{a}: {nthreads} thread(s), wall time per frame {fmt(walls)}", flush=True)


# ---------------------------------------------------------------- GPU
def gpu_part():
    import onnxruntime as ort  # noqa: F401
    from onnx import TensorProto
    from onnx import helper as oh

    from graphs_a50c7591 import DeviceDecoder, _const, bind_run, frame_inputs, load_cudart, session

    cudart = load_cudart(None)
    dd = DeviceDecoder(cudart)
    rot = tj.Rotator()
    INT64_MIN = np.iinfo(np.int64).min

    def rev(nodes, inits, x, axes, tag):
        inits += [_const(f"s_{tag}", np.full(len(axes), -1, np.int64)), _const(f"e_{tag}", np.full(len(axes), INT64_MIN, np.int64)),
                  _const(f"a_{tag}", np.array(axes, np.int64)), _const(f"st_{tag}", np.full(len(axes), -1, np.int64))]
        nodes.append(oh.make_node("Slice", [x, f"s_{tag}", f"e_{tag}", f"a_{tag}", f"st_{tag}"], [f"{x}_rev"]))
        return f"{x}_rev"

    def rotate_graph(h, w, angle, n, cast):
        """n uint8 HWC frames -> n rotated outputs, uint8 (cast: Cast to float, rotate, Cast back)."""
        nodes, inits, outs = [], [], []
        for i in range(n):
            x = f"frame_{i}"
            if cast:
                nodes.append(oh.make_node("Cast", [x], [f"f{i}"], to=TensorProto.FLOAT)); x = f"f{i}"  # noqa: E702
            if angle == 180:
                x = rev(nodes, inits, x, [0, 1], f"r{i}")
            else:
                nodes.append(oh.make_node("Transpose", [x], [f"t{i}"], perm=[1, 0, 2])); x = f"t{i}"  # noqa: E702
                x = rev(nodes, inits, x, [1] if angle == 90 else [0], f"r{i}")
            if cast:
                nodes.append(oh.make_node("Cast", [x], [f"out_{i}"], to=TensorProto.UINT8))
            else:
                nodes.append(oh.make_node("Identity", [x], [f"out_{i}"]))
            oh_, ow = (h, w) if angle == 180 else (w, h)
            outs.append(oh.make_tensor_value_info(f"out_{i}", TensorProto.UINT8, [oh_, ow, 3]))
        ins = [oh.make_tensor_value_info(f"frame_{i}", TensorProto.UINT8, [h, w, 3]) for i in range(n)]
        m = oh.make_model(oh.make_graph(nodes, "rot", ins, outs, inits), opset_imports=[oh.make_opsetid("", 17)])
        m.ir_version = 9
        return m.SerializeToString()

    def resize_graph(h, w, angle, n):
        """n uint8 HWC RGB frames -> float (n,3,640,640); rotation folded into the NHWC->NCHW Transpose + a reversed Slice."""
        nodes, inits = [], [_const("axis0", np.array([0], np.int64))]
        for i in range(n):
            nodes.append(oh.make_node("Cast", [f"frame_{i}"], [f"f_{i}"], to=TensorProto.FLOAT))
            nodes.append(oh.make_node("Unsqueeze", [f"f_{i}", "axis0"], [f"u_{i}"]))
        nodes.append(oh.make_node("Concat", [f"u_{i}" for i in range(n)], ["nhwc"], axis=0))
        perm = [0, 3, 1, 2] if angle in (0, 180) else [0, 3, 2, 1]
        nodes.append(oh.make_node("Transpose", ["nhwc"], ["nchw"], perm=perm))
        x = "nchw"
        if angle:
            x = rev(nodes, inits, x, {90: [3], 180: [2, 3], 270: [2]}[angle], "rot")
        inits.append(_const("sizes", np.array([n, 3, 640, 640], np.int64)))
        nodes.append(oh.make_node("Resize", [x, "", "", "sizes"], ["tensor"], mode="linear", coordinate_transformation_mode="half_pixel"))
        ins = [oh.make_tensor_value_info(f"frame_{i}", TensorProto.UINT8, [h, w, 3]) for i in range(n)]
        out = oh.make_tensor_value_info("tensor", TensorProto.FLOAT, [n, 3, 640, 640])
        m = oh.make_model(oh.make_graph(nodes, "rs", ins, [out], inits), opset_imports=[oh.make_opsetid("", 17)])
        m.ir_version = 9
        return m.SerializeToString()

    for label, (cam, size) in SETS.items():
        jpegs = load(cam, size)
        src = jpegs[0]
        print(f"\n== GPU {label}  {env_line()}", flush=True)
        d1 = report("nvJPEG decode unrotated, 1 frame (+sync)", bench(lambda: dd.decode([src])))  # noqa: B023
        d3 = report("nvJPEG decode unrotated, batch3 (+sync)", bench(lambda: dd.decode(jpegs)))  # noqa: B023
        imgs1, imgs3 = dd.decode([src]), dd.decode(jpegs)
        h, w = imgs1[0].shape[:2]
        host = np.asarray(imgs1[0].cpu())
        rj = {a: rot.rotate(src, a) for a in ANGLES}
        rj3 = {a: [rot.rotate(j, a) for j in jpegs] for a in ANGLES}
        t_tj = {a: report(f"tj3Transform rot{a} on CPU, 1 frame", bench(lambda: rot.rotate(src, a))) for a in ANGLES}  # noqa: B023, F841
        res = {}
        for a in ANGLES:
            dr1 = report(f"nvJPEG decode rotated JPEG rot{a}, 1 frame", bench(lambda: dd.decode([rj[a]])))  # noqa: B023
            dr3 = report(f"nvJPEG decode rotated JPEG rot{a}, batch3", bench(lambda: dd.decode(rj3[a])))  # noqa: B023
            c1 = report(f"(c) 1 frame: tj rotate + nvJPEG rot{a}", bench(lambda: dd.decode([rot.rotate(src, a)])))  # noqa: B023
            c3 = report(f"(c) batch3: 3x tj rotate + nvJPEG batch rot{a}", bench(lambda: dd.decode([rot.rotate(j, a) for j in jpegs])))  # noqa: B023
            res[a] = dict(dr1=dr1, dr3=dr3, c1=c1, c3=c3)  # noqa: C408
        for ep in ("cuda", "trt-rtx"):
            print(f"  -- EP {ep}  {env_line()}", flush=True)
            for a in ANGLES:
                for n, imgs, jl in ((1, imgs1, [src]), (3, imgs3, jpegs)):
                    built = None
                    for cast in (False, True):
                        try:
                            built = session(rotate_graph(h, w, a, n, cast), ep, f"rotate{a} n{n} cast={cast}")
                            break
                        except Exception as e:  # noqa: BLE001
                            print(f"    rotate{a} n{n} cast={cast}: session failed: {type(e).__name__}: {str(e)[:200]}")
                    if built is None:
                        continue
                    outs = bind_run(built, frame_inputs(imgs))
                    got = outs[0].numpy()
                    exact = np.array_equal(got, cv2.rotate(host, CV_ROT[a])) if n == 1 else np.array_equal(
                        got, cv2.rotate(np.asarray(imgs3[0].cpu()), CV_ROT[a]))
                    g = report(f"GPU rotate graph rot{a} n{n} cast={cast} exact={exact}", bench(lambda: bind_run(built, frame_inputs(imgs))))  # noqa: B023, F821
                    t = report(f"(d) nvJPEG + GPU rotate rot{a} n{n}", bench(lambda: bind_run(built, frame_inputs(dd.decode(jl)))))  # noqa: B023, F821
                    res[a][(ep, "rot", n)] = (g, t)
                    del built
            for n, imgs, jl in ((1, imgs1, [src]), (3, imgs3, jpegs)):
                base = session(resize_graph(h, w, 0, n), ep, f"resize n{n}")
                ref = bind_run(base, frame_inputs(imgs))[0].numpy()  # noqa: F841
                tb = report(f"resize-only graph n{n}", bench(lambda: bind_run(base, frame_inputs(imgs))))  # noqa: B023, F821
                tbt = report(f"nvJPEG + resize-only n{n}", bench(lambda: bind_run(base, frame_inputs(dd.decode(jl)))))  # noqa: B023, F821
                for a in ANGLES:
                    folded = session(resize_graph(h, w, a, n), ep, f"resize+rot{a} n{n}")
                    got = bind_run(folded, frame_inputs(imgs))[0].numpy()
                    # check: folded == resize of the cv2-rotated frame (float tolerance)
                    rimgs = [np.ascontiguousarray(cv2.rotate(np.asarray(im.cpu()), CV_ROT[a])) for im in imgs]
                    chk = session(resize_graph(rimgs[0].shape[0], rimgs[0].shape[1], 0, n), "cuda", "check")
                    want = chk.run(None, {f"frame_{i}": r for i, r in enumerate(rimgs)})[0]
                    err = float(np.abs(got - want).max())
                    tf = report(f"resize+rot{a} folded n{n} (max err vs rotate-then-resize {err:.2e})", bench(lambda: bind_run(folded, frame_inputs(imgs))))  # noqa: B023, F821
                    tft = report(f"(e) nvJPEG + folded resize rot{a} n{n}", bench(lambda: bind_run(folded, frame_inputs(dd.decode(jl)))))  # noqa: B023, F821
                    print(f"      extra cost of rotation in the resize graph: {tf - tb:+.1f} us (graph), {tft - tbt:+.1f} us (with decode)")
                    del folded, chk
                del base
        for a in ANGLES:
            print(f"  SUMMARY rot{a}: (c) 1f {res[a]['c1']:.0f} us b3 {res[a]['c3']:.0f} us | decode unrot 1f {d1:.0f} b3 {d3:.0f} | "
                  + " | ".join(f"(d) {k[0]} n{k[2]} {v[1]:.0f} us" for k, v in res[a].items() if isinstance(k, tuple)), flush=True)


if __name__ == "__main__":
    import os
    MY_PID = os.getpid()
    print(f"start {env_line()}")
    {"cpu": cpu_part, "gpu": gpu_part}[sys.argv[1]]()
    print(f"end {env_line()}")
