# Evidence for C75N: the rescued scripts and the lossless turn of JPEG data

This file is the evidence of
[ADR-C75N](../entries/C75N-rescued-scripts-of-the-telemetry-directml-and-jpeg-turn-runs.md). The numbers
come from the result files of a local folder that git ignores. That folder is deleted after this entry.
Each number gives its file and line in that folder. A run cannot be made again in the same state, so
this file replaces a new run ([ADR-6TAA](../entries/6TAA-evidence-scripts-tracked-raw-output-not.md)
item 4).

## 1. The scripts that the entry keeps, and the scripts that it does not keep

| Set | Kept | Not kept, and why |
|---|---|---|
| Telemetry probe | `child.py`, `drive.py`, `mini_graphs.py`, `telemetry_probe.py`, `night.sh` | A second folder with byte-equal copies of `child.py`, `mini_graphs.py` and `telemetry_probe.py`. `wrap.py`: byte-equal to [`../scripts/c6a5_exit_hang/wrap.py`](../scripts/c6a5_exit_hang/wrap.py) without its header line. `measure.py`: equal to the copy of that folder except its local paths and its cache folder |
| DirectML trial | `trial/`: `common.py`, `check_ab.py`, `check_c.py`, `check_c_tight.py`, `check_d.py`, `check_opts.py`, `probe.py`, `summarize_ab.py`, `run.sh`. `branch/`: `cert.py`, `pipeline_dml.py`, `probe_adapter.py`, `probe_forms.py`, `probe_handover.py`, `probe_race.py`, `probe_race2.py`, `probe_upload_forms.py`, `probe_upload_visible.py` | `probe_a.py` (a first look at the upload form that `probe_forms.py` repeats), `pipeline_dml_steady.py` (a copy of `pipeline_dml.py` with one frame size), `time_routes.py` (rough timing). No entry states a number of these three, and their output was not kept |
| JPEG turn study | `bench.py`, `bench_exif.py`, `exif.py`, `tj.py`, `probe.py`, `probe_edges.py`, `probe_exif.py`, `run_gated.sh` | `graphs_a50c7591.py`: byte-equal to `specs/model-sidecar/decisions/scripts/gpu_preprocess_graphs.py` at commit 2635a03e of this repository. `pylib/turbojpeg.py`: PyTurboJPEG 2.6.1, third-party code that no kept script imports. `ljt/`: the libjpeg-turbo documents and licence |

## 2. The lossless turn of JPEG data

`tj3Transform` of libjpeg-turbo turns the coded blocks of a JPEG and writes a new JPEG with no new
encode. The study compared it with a decode, then a turn of the decoded frame.

### 2.1 Pixels (`probe.py`, `probe.log`, one deterministic run)

12 frames of four USB camera models, 36 turns. The reference is `cv2.rotate` of `cv2.imdecode` of the
source frame. A 4:2:2 MCU is 16x8 pixels. A 4:2:0 MCU is 16x16 pixels.

| Frame | Sampling | Sides are MCU multiples | Turns with misplaced edge blocks | Largest difference, other turns |
|---|---|---|---|---|
| 1280x720, 1920x1080 (three 4:2:2 cameras) | 4:2:2 | yes | 0 of 18 | 4 |
| 1280x720 | 4:2:0 | yes | 0 of 3 | 3 |
| 1920x1080 (line 318) | 4:2:0 | no (1080) | 90 and 180: max 219, 73.7 % of values > 1 (lines 323, 334) | 3 (line 345) |
| 640x360 (line 480) | 4:2:0 | no (360) | 90 and 180: max 207 | 3 |
| 424x240 (line 358) | 4:2:2 | no (424) | 180 and 270: max 251, 83.1 % (line 375) | 3 |
| 480x270 (line 398) | 4:2:2 | no (270) | 90 and 180: max 247 | 4 |
| 160x90 (line 438) | 4:2:2 | no (90) | 90 and 180: max 245 | 3 |

- 26 turns have no row or column with a difference above 8. Their largest difference is 4 `uint8` steps.
  The 10 other turns are the turns that `PERFECT` refuses: 10 `REFUSED` lines in `probe.log`.
- `probe_edges.log`: in such a turn, the partial edge blocks stay untransformed at the far
  side. The rest equals the reference shifted by the partial width, for example 8 columns for
  1920x1080 4:2:0.
- `TRIM` drops the partial blocks. 1920x1080 4:2:0 turned by 90 degrees gives 1072x1920 (line 328),
  within 4 steps of the matching part of the reference (line 329).
- A 4:2:2 frame turned by 90 or 270 degrees becomes 4:4:0 (line 14). nvJPEG decodes it on the GPU
  within 1 step of the turned nvJPEG decode of the source (line 17).
- The output has no restart markers (DRI 0, line 14). With `restart_blocks` set, they come back
  (line 52).
- The output is 96.4 % to 100.6 % of the source bytes (`bench_cpu.log` lines 67, 82).

### 2.2 Time on the CPU (`bench.py cpu`, `bench_cpu.log`)

One run. Each cell: 20 warm-up calls, then 5 repeats of 200 calls; the median of the 5 repeats in
microseconds. OpenCV 5.0.0 with 28 threads, numpy 2.4.6 (line 8). The load gate passed (line 6).
"Turn + decode" is `tj3Transform` then `cv2.imdecode`. "Decode + turn" is `cv2.imdecode` then
`cv2.rotate`.

| Frame | Decode alone | `tj3Transform` 90 / 180 / 270 | Turn + decode 90 / 180 / 270 | Decode + turn 90 / 180 / 270 | Lines |
|---|---|---|---|---|---|
| 4:2:2 1280x720 | 2808 | 4032 / 3493 / 3905 | 7633 / 6345 / 7473 | 3624 / 3657 / 3587 | 11-39 |
| 4:2:2 1920x1080 | 5764 | 7928 / 6877 / 9855 | 15192 / 12390 / 17223 | 7940 / 7570 / 7588 | 46-74 |
| 4:2:0 1280x720 | 3042 | 3123 / 2890 / 3410 | 6198 / 5848 / 6329 | 3968 / 4192 / 3791 | 81-109 |
| 4:2:0 1920x1080 | 6868 | 8062 / 7469 / 8785 | 14576 / 13878 / 15164 | 9296 / 9412 / 8744 | 116-144 |

- Turn + decode takes 1.40 (line 99) to 2.27 (line 74) times as long as decode + turn.
- A batch of 3 frames on one thread gives the same order (for example lines 20 and 21: 23862 against
  12157).
- `tj3Transform` releases the GIL. 3 threads give 2.39 to 2.85 times the frames per second of 1 thread
  (lines 42-43, 77-78, 112-113, 147-148).

### 2.3 Time on the GPU path (`bench.py gpu`, `bench_gpu.log`)

One run, the same cell form as 2.2. The load gate did not pass (line 41): another Python process was
on the GPU at the start. `cuda-cu13` 0.3.0 (line 63), nvImageCodec 0.10.0 (`probe.log` line 7).

| Frame | (c) `tj3Transform` on the CPU + nvJPEG, 1 frame | (d) nvJPEG + turn graph on `cuda`, 1 frame | (d) on `trt-rtx`, 1 frame | Lines |
|---|---|---|---|---|
| 4:2:2 1280x720 | 5744 / 5495 / 6996 | 2061 / 1983 / 1956 | 1628 / 1638 / 1692 | 181-183 |
| 4:2:2 1920x1080 | 10166 / 9217 / 13183 | 1528 / 1427 / 1491 | 1438 / 1422 / 1457 | 321-323 |
| 4:2:0 1280x720 | 5610 / 5291 / 5587 | 1561 / 1553 / 1641 | 1513 / 1578 / 1684 | 461-463 |
| 4:2:0 1920x1080 | 9991 / 9584 / 10771 | 1522 / 1442 / 1514 | 1471 / 1474 / 1528 | 601-603 |

Values are for 90 / 180 / 270 degrees, in microseconds.

- The turn graph output equals `cv2.rotate` of the decoded frame in each of 48 cells (`exact=True`).
- A turn graph on `uint8` data does not build on `trt-rtx`: 0 nodes on the EP (line 119). The variant
  with `Cast` to float and back builds, and gives the `trt-rtx` column.
- A turn folded into the resize graph gives the same tensor as a turn, then a resize: largest
  difference 0 in 48 cells. Its time against the resize alone changes from -278 to +680 microseconds,
  so the run gives no cost for it.

## 3. The DirectML trial of 2026-11-18: results that no entry records

Windows 11, one RTX 3070 (DXGI adapter 0), `onnxruntime-windowsml` 1.30.0, from `results/` of the trial.

- Check C tight (`c_tight.json`): the preprocess, then the model, back to back with the outputs in DML
  memory, 300 iterations each: 0 mismatches against the host route for a 3x3 convolution and for
  `yolox-person-n_b3_fp32`.
- Check D (`d.json`, one run, the median of 200 calls after 20 warm-up calls, 3 frames of 1280x720,
  rough timing): upload and bound graph 1.249 ms; bound graph with frames uploaded before 0.623 ms;
  graph with host input and output 2.891 ms; the same graph on the CPU EP 3.896 ms; the CPU
  `preprocess_image` for 3 frames 7.718 ms.
- Session options (`opts.json`): with `enable_mem_pattern` false and sequential, with the defaults,
  and with `enable_mem_pattern` true and parallel, each node runs on DML (34 preprocess nodes, 399
  model nodes), and the outputs are equal.
- Checks A and B (`ab_summary.md`, from `ab.json`): 13 configurations, 2 to 10 runs each. Each is within
  the resize limit on DML and on the CPU EP. DML against the CPU EP: at most 1 step. Only the cubic
  letterbox puts nodes on the CPU EP (2 `Resize`).

## 4. What the files do not confirm

- [ADR-C9ME](../entries/C9ME-exit-hang-rate-with-the-telemetry-switch.md): the local folder keeps 28
  rows only: 1 smoke run, 16 runs of the cells of
  [ADR-BZ7X](../entries/BZ7X-onnx-runtime-telemetry-switch-and-scan.md) (2 for each of 8 cells), and 11
  runs of the series of 60 with 1 hang (run 5, with a stack capture). The other counts and the exit latencies of C9ME are not in the folder. `night.sh`
  gives the design of C9ME: 49 more runs, then 6 rounds of 10 control runs and 20 runs with the switch.
- [ADR-J9KX](../entries/J9KX-exit-hang-of-the-full-run-with-the-telemetry-switch.md): no row of the
  full run is in the folder. `night.sh full` gives 6 rounds for each call. J9KX states 12 rounds, so two
  calls are probable. The hang rule (20 s after the last output) and the configuration agree with
  `drive.py`.
- [ADR-Z5X7](../entries/Z5X7-field-test-state-and-directml.md): no kept script reads the PDH counters of
  the Device item. The pipeline and suite numbers of Z5X7 come from the certify tools, not from these
  folders.
- ADR-BZ7X: the kept library scan has no MIGraphX pack and no Windows ML TRT-RTX package. The claim
  "no client" for them has another source.
- [ADR-W4NW](../entries/W4NW-gpu-preprocess-of-a-model-node-and-its-cpu-warning.md): the certify
  result of `cert.py` in the local folder confirms "300 of 300", "25 of 50" and the equal outputs on 8 frames. The output of
  the other `branch/` probes was not kept.
- The version 3.2.1 of libjpeg-turbo is a fixed string in `bench.py`. No script read it from the DLL.
