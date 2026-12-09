# GPU hands: a second ONNX port of the MediaPipe hand networks

**Status:** open, 2026-12-09. Not a decision. Nothing was built, and nothing was measured.

## Subject

The experiment of [gpu-hands-feasibility.md](gpu-hands-feasibility.md) ran the MediaPipe hand
networks as ONNX models on a GPU. It used the OpenCV Zoo models, and it did not meet its acceptance
for the hand quality and the performance. A second public ONNX port of the same networks exists.
This note records that port, so that a later attempt can start from it.

The questions:

- Do the graphs of the second port run at a batch larger than 1 on `cuda` and `trt-rtx`?
- Do their outputs agree with the MediaPipe Tasks hand landmarker?

## Facts

Marks: **Documented** is a statement of a source. **Guess** is not a fact.

- **Documented:** the port has two ONNX graphs. The palm detection graph has the input
  `Nx3x192x192` and 2016 anchors. The hand landmark graph has the input `Nx3x224x224` and gives 21
  points with x, y and z, the presence, the handedness and the world points
  [@yakhyoMediapipeHandsOnnx].
- **Documented:** the two graphs hold the networks only. The anchor decode, the weighted NMS and
  the ROI mapping run in Python [@yakhyoMediapipeHandsOnnx].
- **Documented:** the weights come from the float32 TFLite models of Google, through the
  conversions of the PINTO model zoo, into PyTorch networks of the repository. A script of the
  repository exports the two ONNX files. No step quantizes the weights
  [@yakhyoMediapipeHandsOnnx].
- **Documented:** the README says that all crops go through the landmark model in one batched run.
  It does not state a tested batch size [@yakhyoMediapipeHandsOnnx].
- **Documented:** the licence of the repository is Apache-2.0 [@yakhyoMediapipeHandsOnnx].
- The feasibility note says that the pinned palm graph of the OpenCV Zoo has fixed batch-one
  values, and that it needs a model preparation before a batch larger than 1
  ([gpu-hands-feasibility.md](gpu-hands-feasibility.md)).
- **Guess:** a port with an `N` batch dimension can remove that model preparation.
- Not recorded: the reason why the experiment of 2026-10-31 did not use this port.
- This project did not download the models of the port and ran no code of it. The parity of the
  port with MediaPipe is not verified.

## Next step

Before a build, measure these things on the two graphs:

1. The node placement on `cuda` and `trt-rtx` at batch 1 and batch 3, with `eps.build_session()`.
2. The landmark difference from the MediaPipe Tasks hand landmarker on the same crops.
3. The time of one call against the MediaPipe hands of the built-in pipelines.

Do not build when a graph has nodes on the CPU EP at batch 3, or when the landmarks do not agree
with MediaPipe within the limit that the measurement entry sets. A model of the port needs an
exporter and the model addition workflow before it goes into the package.
