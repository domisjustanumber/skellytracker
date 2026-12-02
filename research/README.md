# Research notes

This folder holds research notes. A research note records what is known about a subject that the
project examined and did not build, so that a later worker can continue the work.

A research note is not a decision. It changes no rule.

- A measured fact is in a [decision entry](../decisions/README.md). A note cites the entry. It does
  not copy a measured number without the entry ID.
- A note marks each statement as measured by this project, as documented by a vendor, or as a
  guess. A documented statement in a new note has a citation marker. Its entry in
  [`references.bib`](references.bib) of this folder gives the URL and the access date
  ([`CITATIONS.md`](../CITATIONS.md)). A source of research-only work goes in that file, not in the
  `references.bib` of the repository root. When the work of a note is decided, its sources move to
  the root file with the decision entry.
- A note gives the date of its research. A vendor page can change after that date.
- A note ends with the next step: the measurement to make before a build, and the result that means
  "do not build".
- When the work of a note is built or is refused, write a decision entry. Then change the status
  line of the note to name that entry.

| Note | Subject |
|---|---|
| [gpu-jpeg-decode-intel-qsv.md](gpu-jpeg-decode-intel-qsv.md) | The JPEG decode on an Intel GPU with Quick Sync Video |
| [gpu-jpeg-decode-amd-rocjpeg.md](gpu-jpeg-decode-amd-rocjpeg.md) | The JPEG decode on an AMD GPU with rocJPEG |

These notes are byte copies of files of upstream `development` (commit `d683dda4`). They do not have
the form of a note of this folder, and they are not in Simplified Technical English. Do not change
them. Write a new note for new work on their subject.

| Note | File of upstream | Subject |
|---|---|---|
| [stl-tracker-research.md](stl-tracker-research.md) | `rearchitecture-docs/skellytracker-architecture/stl-tracker-research.md` | The pose of a rigid object from its 3D model (an STL file). Read only. Nothing was built. |
| [gpu-hands-feasibility.md](gpu-hands-feasibility.md) | `GPU_HANDS_FEASIBILITY.md` | MediaPipe hand models as ONNX models on a GPU. The experiment did not meet its acceptance. |
