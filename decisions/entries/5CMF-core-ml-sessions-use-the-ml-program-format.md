# 5CMF — Core ML sessions use the ML Program format

**Status:** accepted, 2026-12-26 (user).

This entry adds to [ADR-1N9Y](1N9Y-ep-store-install-and-certification-consolidation.md) item 2, for `coreml` only.

## Decision

1. Each `coreml` session gets `ModelFormat=MLProgram`, also the session of the install check and a session with
   options of the caller. The EP catalog holds the value in `options.fixed`.
2. `ModelFormat` is not an allowed option: a caller cannot go back to `NeuralNetwork`.
3. The old tracker keeps its own Core ML options.

## Reason

- With no value, ONNX Runtime 1.30.0 uses `NeuralNetwork`. On an Apple M5 Pro with macOS 27.0.1, that format put
  396 of 398 YOLOX nodes and 458 of 460 RTMW nodes on the CPU in fp16, failed to build YOLOX in fp32, and put no
  node of RF-DETR on Core ML.
- With `MLProgram` on the same Mac, `YOLOX+RTMW` in fp16 took 13.35 ms for a frame of 3 cameras, against 179.3 ms.
  397 of 398 YOLOX nodes and 457 of 460 RTMW nodes ran on Core ML. fp32 and RF-DETR also ran.
- `MLProgram` needs macOS 12 or later. The ONNX Runtime wheel needs a later macOS than that.
- A copy that an older version compiled is not used: ONNX Runtime keeps the two formats in different folders.

## Evidence

- The measurements are from the review of the
  [FreeMoCap pull request](https://github.com/freemocap/freemocap/pull/998#issuecomment-8076092237), 2026-12-25. The
  project has no Mac: we did not repeat them.

## Not verified

- macOS 15. A report of wrong fp16 outputs with `MLProgram` on macOS 15 needed `RequireStaticInputShapes=1`
  ([onnxruntime issue 32569](https://github.com/microsoft/onnxruntime/issues/32569)). This package does not set
  that option.
