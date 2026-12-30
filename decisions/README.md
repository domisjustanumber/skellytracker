# Decision log

This log records technical decisions for skellytracker with their reasons and evidence. `ADR-XXXX` in the
code and in the documents is the entry `entries/XXXX-<subject>.md`. It holds the decisions that apply to
this package and the older entries that the code and the documents cite. The
[complete log](https://github.com/domisjustanumber/skellytracker/blob/bfa18c86500a244cb8bb5bf21f65eade9575ab2f/decisions/README.md)
of the development branch also holds the entries that nothing here cites, for example about the certify
suite, the exporters and JPEG decoding.

The decisions about the format of a sidecar or of a pipeline file are in the logs of skellyspecs: the
[spec log](https://github.com/domisjustanumber/skellyspecs/blob/1e971bf9a5eb1920d55557f20016cc67285690be/model-sidecars/decisions/README.md) and the
[pipeline spec log](https://github.com/domisjustanumber/skellyspecs/blob/1e971bf9a5eb1920d55557f20016cc67285690be/tracker-pipelines/decisions/README.md). Code that
cites one of them names it `skellyspecs ADR-XXXX`. The one exception is ADR-HB6X in
`core/pipelines/params.py`: that text is also in the pipeline schema of skellyspecs.

## Index

### Active

These entries are `accepted`.

| # | Decision | Status |
|---|----------|--------|
| [T6XK](entries/T6XK-import-of-files-that-another-program-made.md) | The import of files that another program made: a sidecar from outside, one check, all or nothing, no replace without the word of the user; one Python environment for such programs | accepted |
| [5M3Z](entries/5M3Z-import-of-a-deeplabcut-project-of-the-user.md) | The import of a DeepLabCut project of the user: a converter in its own environment, a model and a pipeline as files of the user, an unknown license | accepted |
| [7QKD](entries/7QKD-one-downloads-folder-with-a-list-and-removal.md) | One downloads folder for an application; MediaPipe task files with a hash; experimental and enabled sources of the user; one list with sizes and licenses; removal of only downloaded files | accepted |
| [F5K4](entries/F5K4-directml-takes-no-intel-integrated-gpu-by-default.md) | `directml` takes no Intel integrated GPU unless a caller names its device key (`default_exclusions`) | accepted |
| [FZ7Y](entries/FZ7Y-fp32-default-on-directml.md) | fp32 is the default precision on `directml`; the published fp16 files stay | accepted |
| [5CMF](entries/5CMF-core-ml-sessions-use-the-ml-program-format.md) | Each `coreml` session uses `ModelFormat=MLProgram`; a caller cannot change it | accepted |
| [W3DM](entries/W3DM-directml-leaves-the-field-test.md) | `directml` is `ready` with no opt-in and no certify report; Auto never selects it | accepted |
| [H2VD](entries/H2VD-offers-editing-and-ep-choice-for-an-application.md) | What an application needs: pipeline offers, a safe save for the user, all problems of a config, the facts of the format, the EP choice with its texts | accepted |
| [P3Y5](entries/P3Y5-first-upstream-release-of-the-pipelines.md) | First upstream release of the pipelines: beside the old tracker, `cuda` pack for both, decoded frames only, no certify, check rule off by default | accepted |
| [0XW9](entries/0XW9-entry-points-layout-guard-test-and-session-code.md) | Entry points `detectors` and `pipelines`; `system/`, `metrics/`, `eps/` under an eager `core`; one `eps` guard test; new session code in `core/eps/` | accepted |
| [3KHA](entries/3KHA-fp32-default-on-gtx-16-with-cuda.md) | fp32 is the default precision on a GTX 16 GPU with `cuda` (`precision_exclusions`); replaces P1F3 item 12 | accepted |
| [M6R2](entries/M6R2-verify-never-reuses-a-failed-result.md) | `verify()` reuses a stored result only when it passed; a `verify-failed` pack verifies again with no `force` | accepted |
| [P1F3](entries/P1F3-hardware-probe-devices-and-multi-gpu.md) | Hardware probe fields; `free_vram`; `device_key`; default GPU by VRAM; a run splits its cameras across GPUs; no pre-Turing GPUs | accepted |
| [21BK](entries/21BK-quick-check-local-pass-and-hand-in.md) | Quick check in a child process on the user's pipeline; local pass; hard failures; passive record; hand-in | accepted |
| [1N9Y](entries/1N9Y-ep-store-install-and-certification-consolidation.md) | Consolidation of MF2R: EP catalog, lock and store; download after the user accepts; the evidence file; the pass rule; links to the documents that state them | accepted |
| [6A1Y](entries/6A1Y-field-test-and-amd-eps-consolidation.md) | Consolidation of Z5X7 and XSE7: the field-test state and its opt-in, built-in `directml`, the `migraphx` ROCm packs and the Windows ML EPs | accepted |
| [4RWX](entries/4RWX-sessions-and-errors-consolidation.md) | Consolidation of D8DH: `core/errors.py`, the exit-code table, the ready rule, `build_session()` and no EP variables | accepted |
| [J4SH](entries/J4SH-pipeline-api-second-consolidation.md) | Second consolidation of the pipeline entries: links to the pipeline spec and the package docstrings, and the Python API text that they do not state | accepted |
| [4JAW](entries/4JAW-rulings-of-2026-11-23-on-sessions-the-certify-prompt-and-linux.md) | Thread counts and optimization level as session attributes; freemocap stores "do not ask again"; catalog sets `enable_cuda_graph`; Linux only through certify | accepted |
| [0GHT](entries/0GHT-python-3-13-in-each-environment.md) | Python 3.13 in each environment; `fill` requires `--root` and refuses the hand-over folder | accepted |
| [X08T](entries/X08T-amd-eps-rocm-wheels-and-field-test-offer.md) | AMD: ROCm 10.2 wheels in the `migraphx` pack; no Windows ML `migraphx`; field-test EPs in the prompt | accepted |

### Proposed

These entries wait for a decision.

| # | Decision | Section | Status |
|---|----------|---------|--------|
| [ST6J](entries/ST6J-conformance-suites-of-skellyspecs-through-an-adapter.md) | The conformance suites of skellyspecs run through an adapter; the pin is in `pyproject.toml`; no import of skellyspecs | none | proposed |

The older entries are in [historical.md](historical.md), and the measurements are in [evidence.md](evidence.md).

## Rules

- Read the Active entries that apply to your task. Then you do not repeat a settled question. Read an
  older entry only to find the reason for a decision.
- When a decision changes, add an entry that supersedes the old one, and change its status and its row.
  The text of a decided entry stays as it is.
- A decision that a document or the code cites must be in an entry of this log or of a skellyspecs log.
