# FZ7Y — fp32 is the default precision on DirectML

**Status:** accepted, 2026-12-26 (user).

This entry changes item 5 of [ADR-Z5X7](Z5X7-field-test-state-and-directml.md) (consolidated in
[ADR-6A1Y](6A1Y-field-test-and-amd-eps-consolidation.md)): the precision order of `directml`.

## Decision

1. The row of `directml` in `ep_catalog.yaml` has `precision_order: [fp32, fp16]`. fp16 runs when a caller or a
   node names it.
2. The published fp16 files do not change for DirectML. They run on `cuda` and `trt-rtx`.
3. `directml` stays an explicit choice of the user ([ADR-W3DM](W3DM-directml-leaves-the-field-test.md) item 3).

## Reason

Measured on 2026-12-26 with an RTX 3070 (driver 610.88), ONNX Runtime 1.30.0 and DirectML 1.15.4:

| Files | fp16 | fp32 |
|---|---|---|
| YOLO26 detect and pose, 10 files | no session builds (`80070057`), so the pipeline stops | each session builds |
| RTMW x-384, 654 persons | no finite output for 79 persons | a result for each person |
| RTMW x-256, 654 persons | no finite output for 6 persons | a result for each person |

A session that does not build raises `SessionCreationError`. No code tries the other precision.

## Consequences

- A run on `directml` is slower. fp32 took 1.7 to 2.1 times the time of fp16 on the RTX 3070 (RTMW m, RTMPose m-256,
  YOLOX m; model alone, a batch of 3).
- fp32 is not a proof of correct results. On an Intel UHD Graphics 770 (driver 32.0.101.7088), the fp32 files of RTMW
  x-384 and RTMPose m-256 gave wrong results for the second and the third person of each batch of 3. The L3 check of
  `verify()` cannot see this: its probe model has a batch of 1.
- No AMD GPU and no other Intel GPU is measured.
- The catalog revision changes, so each stored L3 verdict has an other key.

## Evidence

OpenMMLab-Exporter ADR-G0WY and ADR-A3GM (commit `bc7edf3`), Ultralytics-Exporter ADR-GPY0 (commit `38093c3`). Test:
`test_select_precision` of `skellytracker/tests/test_eps_recommend.py`.

## Alternatives rejected

- New fp16 files for DirectML. The YOLO26 files stay as the upstream export makes them, and the cause of the RTMW
  fault is not known.
- A second try with fp32 after an fp16 session fails. It does not help RTMW: that session builds, and its results are
  wrong.
