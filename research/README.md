# Research notes

This folder holds the research notes of the project and their sources. [`AGENTS.md`](AGENTS.md)
gives the rules of a note.

## The form of a note

A note has these parts:

1. A title.
2. A status line with the date of the research. The status is `open`, or it cites the decision
   entry that built or refused the work. A source can change after the date.
3. The subject and the questions of the research.
4. The facts. Mark each statement as measured by this project, as documented by a source, or as a
   guess. A measured statement cites its decision entry. A documented statement has a citation
   marker.
5. The next step: the measurement to make before a build, and the result that means "do not build".

## Notes

| Note | Subject |
|---|---|
| [gpu-jpeg-decode-intel-qsv.md](gpu-jpeg-decode-intel-qsv.md) | The JPEG decode on an Intel GPU with Quick Sync Video |
| [gpu-jpeg-decode-amd-rocjpeg.md](gpu-jpeg-decode-amd-rocjpeg.md) | The JPEG decode on an AMD GPU with rocJPEG |
| [opentelemetry-for-metrics.md](opentelemetry-for-metrics.md) | The OpenTelemetry form for the system and metrics records and the pipeline timing. Nothing was built. |
| [gpu-hands-second-onnx-port.md](gpu-hands-second-onnx-port.md) | A second ONNX port of the MediaPipe palm and hand networks, with a batch dimension. Read only. Nothing was built. |

These notes are byte copies of files of upstream ([`AGENTS.md`](AGENTS.md#research-notes)).

| Note | File of upstream | Subject |
|---|---|---|
| [stl-tracker-research.md](stl-tracker-research.md) | `rearchitecture-docs/skellytracker-architecture/stl-tracker-research.md` | The pose of a rigid object from its 3D model (an STL file). Read only. Nothing was built. |
| [gpu-hands-feasibility.md](gpu-hands-feasibility.md) | `GPU_HANDS_FEASIBILITY.md` | MediaPipe hand models as ONNX models on a GPU. The experiment did not meet its acceptance. |
