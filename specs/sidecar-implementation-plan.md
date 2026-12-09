# Implementation Plan: Phases to the Exporter Checkpoint

> **Decisions.** The decisions behind this plan are recorded in the decision log, [`decisions/`](../decisions/README.md). The phases and their order follow [ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md). The dependency pins and the GPU EP packs follow [ADR-N6E8](../decisions/entries/N6E8-onnxruntime-1-30-on-each-os.md). The implementation-stage work follows [ADR-AMJ8](../decisions/entries/AMJ8-replace-package-onnx-detectors.md) (replace the package ONNX detectors) and [ADR-0XW9](../decisions/entries/0XW9-entry-points-layout-guard-test-and-session-code.md) (the entry points and the layout). The pipeline design is in [ADR-7NY2](../decisions/entries/7NY2-pipeline-form-graph-and-nodes.md), [ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md), [ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md), [ADR-3SF2](../decisions/entries/3SF2-pipeline-spec-and-node-workflow.md), [ADR-0WTV](../decisions/entries/0WTV-system-metrics-and-pipeline-timing-helper.md) and the [pipeline log](../../skellyspecs/tracker-pipelines/decisions/README.md). The sidecar names follow [ADR-88WQ](../decisions/entries/88WQ-sidecar-vocabulary.md) and [ADR-GKD1](../decisions/entries/GKD1-estimator-type-says-the-crop.md). Entries 0002 to 0007 record the decisions of M1 to M5 ([History](https://github.com/domisjustanumber/skellytracker/blob/38ccc3d8693f4e9c5188cc6f2c66bbc68b04cb59/specs/sidecar-implementation-plan.md#history)). This plan stays until the user decides to delete it ([ADR-5WKW](../decisions/entries/5WKW-implementation-work-in-the-plan.md)). Record a new decision as a decision entry, not in this plan.

> Status: **M1 to M5 are done. Phase 0 is done. Phase 1 started on 2026-11-12, and stages 1.1 to 1.10 are done. Stage 1.11 is started. Stage 2.6 is in progress.** Phase 0 is in the spec-build stage, and phase 1 is in the implementation stage ([Stages](../../skellyspecs/model-sidecars/model-addition-workflow/README.md#stages)). The [stage order](#stage-order) gives each stage. The "Status" line of each stage gives its state.

## Context

The sidecar spec ([`model-sidecars/`](../../skellyspecs/model-sidecars/README.md) of `../skellyspecs`) defines a YAML "sidecar" format that describes the runtime I/O contract for ONNX detector/pose models: input tensor shape, normalization, resize, batching, output semantics, and decode logic. Two commits (`ec12b32`, `837bd09`) landed the spec document itself; this plan implements it in code.

The implementation-stage work re-implements each package ONNX detector on a fixed-batch, spec-compliant model from the exporters, starting with `yolox-person` and `rtmw-wholebody133`. The old detectors, their sidecars and their golden fixtures are deleted and replaced. They do not migrate to the spec ([ADR-AMJ8](../decisions/entries/AMJ8-replace-package-onnx-detectors.md)). The new code goes beside the old code. Phase 2 deletes the old code ([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md)). MediaPipe stays outside the spec and keeps working. Two entry points, `detectors` and `pipelines`, list the models and the pipelines and start a pipeline run ([ADR-0XW9](../decisions/entries/0XW9-entry-points-layout-guard-test-and-session-code.md)).

Explicitly out of scope for this repo/plan: the skellycam API surface that exposes available models to FMC, and the FMC pipeline-builder UI. Those live in other repos.

## Checkpoint

At the checkpoint, agents can build the exporters again and add their new models and pipelines
([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md) item 2). The checkpoint has:

- each dependency bumped and pinned ([1.1](#11-dependencies));
- the MediaPipe Holistic task ([1.8](#18-mediapipe-holistic-runner));
- `yolox-person` and `rtmw-wholebody133` with a fixed batch and the batch conversion
  ([1.7](#17-standalone-generic-detectors-was-n4), [1.9](#19-the-first-new-models-was-n5));
- the API for the sidecar models (`detectors`, [1.4](#14-spec-loader-was-n1) to
  [1.7](#17-standalone-generic-detectors-was-n4)), the pipelines (`pipelines`,
  [1.10](#110-the-pipeline-api-was-p)) and the hardware and EPs
  ([1.3](#13-hardware-and-ep-api));
- the pipeline spec, with its contribution and implementation process
  ([0.2](#02-pipeline-contribution-and-implementation-process));
- the sidecar spec, with its implementation process ([0.1](#01-acceptance-gate-and-patch-process));
- an up-to-date exporter kit: the draft exporter guide, the templates and the skills
  ([0.3](#03-exporter-kit)).

The pre-release of [1.11](#111-checkpoint-the-200-pre-release) marks the checkpoint. Then agents
build the exporters again ([phase 2](#phase-2--after-the-checkpoint)).

## Stage order

**Status: phase 0 is done. Stages 1.1 to 1.10 are done. Stage 1.11 is started.**

Each stage of phase 1 and phase 2 changes package code. The gate of phase 0 is met
([ADR-V6G2](../decisions/entries/V6G2-implementation-stage.md)). The stages give the order of the
work and hold their items.

| Stage | Needs | Gate | Working ONNX code after the stage |
|---|---|---|---|
| **Phase 0, spec-build stage** | | | |
| 0.1 Acceptance gate and patch process | — | `tools/run_checks.py`; tests of the patch handling | old |
| 0.2 Pipeline contribution and implementation process | — | `tools/run_checks.py` | old |
| 0.3 Exporter kit | 0.1, 0.2 | `tools/run_checks.py`; the user accepts the kit | old |
| 0.4 Merge `hw-and-ep-work` | — | `tools/run_checks.py` after the merge; stage 1.3 is written | old |
| 0.5 Gate: the implementation stage | 0.1 to 0.4 | a new entry of the user | old |
| **Phase 1, implementation stage** | | | |
| 1.1 Dependencies | 0.5 | the gates of [ADR-N6E8](../decisions/entries/N6E8-onnxruntime-1-30-on-each-os.md) item 7 | old |
| 1.2 Package layout | 1.1 | full suite with no change of expected values | old |
| 1.3 Hardware and EP API | 1.2 | the default suite offline; the `ep_pack` and PyInstaller jobs; the local GPU gate | old |
| 1.4 Spec loader | 1.2 | new validation tests; each reference example validates | old |
| 1.5 Spec processing | 1.4 | the vector cases of the new entries agree; the old entries do not change | old |
| 1.6 Catalog and `detectors` | 1.4 | catalog tests on temporary roots; static-table test | old |
| 1.7 Standalone generic detectors | 1.5, 1.6 | detector tests on generated ONNX models; old tests unchanged | old, and the new detectors on a generated model |
| 1.8 MediaPipe Holistic runner | 1.2 | the expected point sets; MediaPipe tests unchanged | old |
| 1.9 `yolox-person`, `rtmw-wholebody133` | 1.7, 0.1 | the model gate at the detector level, run locally | old, and the new detectors |
| 1.10 Pipeline API | 1.3, 1.7, 1.8, 1.9, the pipeline spec | the gate of 1.10 | old, and the new pipelines |
| 1.11 Checkpoint: the 2.0.0 pre-release | 1.10, 0.3 | [ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md) item 5 | old, and the new pipelines |
| **Phase 2, after the checkpoint** | | | |
| 2.1 Delete the old YOLOX and RTMW | 1.11 | full suite without the deleted tests | new YOLOX and RTMW pipelines, old RTMPose |
| 2.2 RTMPose `body17`, `hand21`, `face106` | 1.11, the exporter | the model gate; `rtmpose-body-hands-face` runs | all new, and old RTMPose |
| 2.3 Delete the old RTMPose, the old loader and the old processing | 2.2 | full suite; vector tests | new ONNX only, old run code |
| 2.4 Delete the old run code | 2.3 | full suite; each built-in runs as a pipeline config | new only, as pipeline configs |
| 2.5 Release 2.0.0 | 2.4 | full suite; the ruff rule review; the test coverage review | new only, as pipeline configs |

Stages 1.3 and 1.8 need only 1.1 and 1.2. They can run in parallel with 1.4 to 1.7.

Stages 2.1, 2.3 and 2.4 are on hold from 2026-12-02 ([ADR-6Z51](../decisions/entries/6Z51-working-branch-upstream-merge-and-old-tracker.md) item 3).

Former names. The decision entries and older text use these names:

| Former name | Stage |
|---|---|
| L (layout, MediaPipe 1.2.2, Python 3.13, no Intel Mac) | 1.1 and 1.2 |
| N1, N2, N3, N4, N5 | 1.4, 1.5, 1.6, 1.7, 1.9 |
| Pre-release 2.0.0 | 1.11 |
| P | 1.10 |
| Da, N6, Db, Dc | 2.1, 2.2, 2.3, 2.4 |
| M6 to M12 | See [Moved sections](https://github.com/domisjustanumber/skellytracker/blob/38ccc3d8693f4e9c5188cc6f2c66bbc68b04cb59/specs/sidecar-implementation-plan.md#moved-sections) |

Rules for each stage:

- Phase 0 changes no file under `skellytracker/` ([ADR-0014](../decisions/entries/0014-spec-lifecycle.md)).
- The old ONNX detectors, the old loader `core/sidecar/`, the old processing modules, `core/tracker/`
  and the old detector contract do not change until their replacements pass the gate. Then a
  deletion stage removes them.
- New code does not import the old loader, the old processing modules, `core/tracker/` or the old
  detector contract. No shared function gets a legacy switch.
- New code takes the execution provider as `execution_provider`. The old demos with `provider=` are
  replaced code ([ADR-AMJ8](../decisions/entries/AMJ8-replace-package-onnx-detectors.md)).
- New code uses the current sidecar names
  ([ADR-88WQ](../decisions/entries/88WQ-sidecar-vocabulary.md);
  [ADR-GKD1](../decisions/entries/GKD1-estimator-type-says-the-crop.md)). The old package code keeps
  the old names until a deletion stage removes it.
- MediaPipe works after each stage. The MediaPipe tests keep their expected values, except in the
  one commit of the MediaPipe change (1.1) and in 2.4.
- Do not change the MediaPipe tests to close their detectors or to add teardown. These tests show
  the timestamp defect when it comes back
  ([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md) item 9).
- Each commit has one kind of change. Load the skills
  [`commit-files`](../.claude/skills/commit-files/SKILL.md) and
  [`stack-commit`](../.claude/skills/stack-commit/SKILL.md) before a commit.

Reason for the order: the old detectors call `load_sidecar` at import (for example
`rtmpose_body_detector.py`). A change of `core/sidecar/` in place makes them fail at import. A
change of `processing/` in place changes their output.

## Phase 0 — Spec-build stage

Phase 0 is done. The full text of each done stage of phase 0 and phase 1, and the History of M1 to
M5, are in the [plan at commit `38ccc3d8`](https://github.com/domisjustanumber/skellytracker/blob/38ccc3d8693f4e9c5188cc6f2c66bbc68b04cb59/specs/sidecar-implementation-plan.md).

### 0.1 Acceptance gate and patch process

**Status: DONE (2026-11-12).** It carries out [ADR-6J8E](../decisions/entries/6J8E-exporters-run-released-skellytracker.md)
and [ADR-JJ7E](../decisions/entries/JJ7E-no-upstream-case-verified-by-skellytracker.md). The rules
of the pre-release stand beside the current rules under the marker "From the 2.0.0 pre-release".
Stage 1.11 deletes the current rules that they replace.

### 0.2 Pipeline contribution and implementation process

**Status: DONE (2026-11-12).** It carries out [ADR-3SF2](../decisions/entries/3SF2-pipeline-spec-and-node-workflow.md)
item 7 and [ADR-271H](../decisions/entries/271H-pipeline-bundles.md). The run gate of a pipeline
bundle is open in stage 1.10.

### 0.3 Exporter kit

**Status: DONE (2026-11-12).** The user accepted the kit. The exporter guide, the templates and the
skills that exporter agents read are in `skellyspecs`
([ADR-S008](../decisions/entries/S008-specs-pin-and-links-to-skellyspecs.md)). Stage 1.11 sets the
version of the pre-release pin.

### 0.4 Merge `hw-and-ep-work`

**Status: DONE (2026-11-12).** The six commits of the EP device check suite are on the working
branch ([ADR-V9NK](../decisions/entries/V9NK-ep-device-checks-evidence.md)).

### 0.5 Gate: the implementation stage

**Status: DONE (2026-11-12).** [ADR-V6G2](../decisions/entries/V6G2-implementation-stage.md)
declares the implementation stage. The working branch goes to upstream `development` as one PR
([ADR-S008](../decisions/entries/S008-specs-pin-and-links-to-skellyspecs.md) item 6).

## Phase 1 — Implementation stage

### 1.1 Dependencies

**Status: DONE (2026-11-12).** [ADR-N6E8](../decisions/entries/N6E8-onnxruntime-1-30-on-each-os.md) gives the rules.

### 1.2 Package layout

**Status: DONE (2026-11-16).** The release workflow runs the check `tools/check_dist_onnx.py` after
`flit build`. Stage 2.3 moves `core/detectors/shared/`. Stage 2.4 deletes `core/tracker/`.

### 1.3 Hardware and EP API

**Status: DONE (2026-12-09), except the items below.** Stage 0.4 (Merge `hw-and-ep-work`) wrote this
stage on 2026-11-12. Steps 1 to 18 were done on 2026-11-16. Each part of the gate is met:

- The default suite passes locally on Windows. The `ep_pack` test and the frozen smoke test pass
  locally on Windows.
- The job `pyinstaller` of `tests-full.yml` passed in run 43912761747. This gate part is met.
- The `ep-pack` job (`.github/workflows/ep-pack.yml`) passed on Linux, macOS and Windows in run
  43917772441. This gate part is met. In run 43910358178 the Windows job and the Linux job failed on
  runners with an AMD CPU: the OpenVINO test pack registers and lists no device.
  [ADR-FQ9A](../decisions/entries/FQ9A-selftest-test-pack-on-a-host-with-no-intel-device.md) gives
  the rule for such a host.
- The default suite passes with the network off
  ([ADR-1VCF](../decisions/entries/1VCF-default-suite-with-the-network-off.md)). This gate part is met.
- The local GPU gate ran on an RTX 3070 ([ADR-73Q4](../decisions/entries/73Q4-local-gpu-gate-of-the-ep-api.md)).
  Each part passes. The 4 fp16 files of the package sidecars have 0 nodes on the CPU EP with `cuda`
  and with `trt-rtx` ([ADR-E5PE](../decisions/entries/E5PE-fp16-placement-of-the-prod-files.md)). This
  gate part is met.
- [ADR-0YYY](../decisions/entries/0YYY-host-reader-costs.md) has the costs of the host readers.

Not done in this stage:

- `install(plan, from_dir=...)` from an unpacked pack folder. It installs from the wheels of the
  lock only.
- `InstallResult.needs_worker_restart` is always false: no code tracks the packs of other processes.

Facts from other systems. No person runs a script by hand on an other system. Each fact below comes
from a certify report of a freemocap build
([Other systems only through certify](../AGENTS.md#other-systems-only-through-certify);
[ADR-Q7VQ](../decisions/entries/Q7VQ-certify-rulings-of-2026-11-20.md) item 1). Each fact is not
verified until its report exists. [hardware-runs.md](../decisions/hardware-runs.md) holds the runs.
`core/eps/certify_checks.yaml` holds the checks.

| Fact | The check of `skellytracker.certify()` that gives it | System |
|---|---|---|
| The host readers: the IOKit reader of macOS and the `pci.ids` lookup of Linux ([ADR-Q4BF](../decisions/entries/Q4BF-host-probe-without-losses-for-freemocap.md)) | The block `host` of each report | Linux, macOS |
| One pipeline run on `cpu` | `cpu:video`, `cpu:live` | Linux, macOS |
| The EP status; the pack preloads and the driver branch rule of Linux | `<label>:probe` of `cuda` and `trt-rtx`; an EP that cannot run is `not-run` with `ep-<state code>` | Linux with an NVIDIA GPU |
| The `coreml` EP, with its fp16 files | `coreml:probe`, `coreml:video`, `coreml:live` | An Apple Silicon Mac |
| `cuda` on CC 7.5, and `trt-rtx` refused with a reason | The roll-up check `cuda@<device>`; `trt-rtx` is `not-run` with `ep-<state code>` | A GTX 1650 (CC 7.5, 4 GB), Windows and Linux |
| The built-in pipeline on `cuda` with fp16 on 1, 3 and 6 cameras, with the peak VRAM | `<label>:pipeline-1`, `<label>:pipeline-3`, `<label>:pipeline-6` (level `full`): `peak_vram_mib`. A run with no VRAM left is `not-run` with its exception class | A GTX 1650 |
| A session runs on the GPU that it asked for | `<label>:pipeline-<n>` (level `full`): `other_gpu_vram_rise_mib`. One label for each GPU | A system with two NVML GPUs |

- All GPU evidence of the package code is from one RTX 3070 with CC 8.6 and 8 GB
  ([ADR-73Q4](../decisions/entries/73Q4-local-gpu-gate-of-the-ep-api.md)).
  [ADR-V9NK](../decisions/entries/V9NK-ep-device-checks-evidence.md) has the GTX 1650 facts so far,
  from separate scripts with no real model.
- `other_gpu_vram_rise_mib` reads the VRAM of the whole GPU, from NVML only. A system with one
  NVIDIA GPU and one GPU of an other vendor gives no reading. The device match of the verification
  by the GPU load is not built: build it only when a report from a system with two GPUs shows that
  this number does not settle the question.
- No certify check runs fp32 on `cuda`, or `prefer_nhwc` 0 against 1. The run uses the default
  precision and the default options of the EP. The two runs of the plan of 2026-11-17 (fp32 on 3
  cameras on a GTX 1650; `prefer_nhwc` 0 and 1 with fp16) are measurements, not certify checks:
  their answer changes no verdict. They are in the hardware runs.
- On one GPU, the run does not use `vram_reserve_bytes`, and no code checks that the models fit.
- freemocap adds one realtime run on `cuda` on the GTX 1650.

Names: `run_devices()` and `RunDevice` keep their proposed names. The modules of `core/eps/` are
`recommendation.py`, `installer.py`, `registration.py`, `verification.py`, `self_test.py`, `state.py`
(`status()`, `check_start()`), `session.py` and `cli.py`. A consumer of the EP store is `environment`
or `frozen`.

It needs 1.1 and 1.2. It can run in parallel with 1.4 to 1.7. Stage 1.10 (The pipeline API) needs
it. It builds `core/system/`, `core/metrics/` and `core/eps/` under the eager `core`
([ADR-0XW9](../decisions/entries/0XW9-entry-points-layout-guard-test-and-session-code.md) item 3), the GPU EP
packs ([ADR-N6E8](../decisions/entries/N6E8-onnxruntime-1-30-on-each-os.md) item 3) and
the EP rules of [ADR-9NW0](../decisions/entries/9NW0-ep-keys-options-and-failures.md). Rules of the stage:

- `eps.build_session()` serves only the new code, not `OnnxSession` or `Tracker.create`. This stage
  does not change old core files. Stage 2.4 deletes `core/sessions/`
  ([ADR-D8DH](../decisions/entries/D8DH-sessions-errors-and-the-ready-rule.md)).
- `eps` reads no sidecar. The caller fills `ModelRef` from the new loader of stage 1.4.
- `system`, `metrics` and `eps` can import `core` code. One guard test stays: a fresh
  `import skellytracker.core.eps` loads no `onnxruntime`. The freeze rule stays: no import by a
  computed name; a lazy import is a plain statement in a function body.
- New direct dependencies, with exact pins: `nvidia-ml-py`, `psutil` (Windows marker only) and
  `platformdirs`. No `certifi`.
- An EP flow has no licence accept step. A pack shows a plain licence link.

Items ([ADR-0WTV](../decisions/entries/0WTV-system-metrics-and-pipeline-timing-helper.md) item 1;
[ADR-P1F3](../decisions/entries/P1F3-hardware-probe-devices-and-multi-gpu.md)):

- **Records.** Each record is a `@dataclass(frozen=True)` with no `dict` field. Memory is `int` bytes, time is `int` ns, and a field that ends in
  `utilization` is a `float` ratio from 0 to 1. Vendor data goes in a last field
  `nvidia: Nvidia<Name> | None = None`. The join key of a GPU is `pci_bus_id`, else an OS id.
  `device_key` is `<kind>:<pci_vendor>:<pci_device>:<n>` (for example `gpu:10de:2484:0`), with `n`
  the rank by `pci_bus_id`. No text holds an absolute path or a hostname.
- **Caller rules.** The probes and the sampler make no CUDA call and load no EP library. They do not
  raise for missing hardware or ORT: the field is `None`, with one line in `probe_errors` or
  `sample_errors`. Each call is thread-safe. NVML access resets after a fork.
- **`core.system`.** `probe_host()`, `probe_runtime()`, `probe_environment()` (each cached) and
  `probe_loaded_libraries()`. `HostInfo` has the OS, `os_build`, `native_arch`, CPU, memory, `gpus`
  (PCI ids, LUID, driver, VRAM; NVIDIA UUID and compute capability), virtualization and container.
  `probe_runtime()` gives facts only. The private readers are in `core/_hardware/`: NVML, the OS
  readers, Windows PDH, DXGI, and one D3DKMT adapter-address query only for the LUID-to-bus-id join.
- **`core.metrics`.** `LiveSampler.sample(pids)` gives `LiveSample` (CPU, memory, each asked process
  with RSS and Windows PDH VRAM, each NVML GPU). `free_vram(device)` is one NVML read with no state; it gives `None` with no NVML value.
- **EP catalog.** `core/eps/ep_catalog.yaml` (by hand) and `core/eps/ep_lock.yaml` (only
  `tools/ep_catalog.py --refresh` writes it: URL, sha256 and sizes of each wheel)
  ([ADR-MF2R](../decisions/entries/MF2R-ep-store-install-and-certification.md)):

  | Key | Kind | Pack, or the EP name | Floors |
  |---|---|---|---|
  | `trt-rtx` | plugin, GPU | `onnxruntime-ep-nv-tensorrt-rtx-cu13==0.5.0` (PyPI) | NVIDIA CC ≥ 8.0, driver branch ≥ R580 on Windows, ≥ R590 on Linux |
  | `cuda` | plugin, GPU | `onnxruntime-ep-cuda13==0.2.0` with `nvidia-cublas==13.8.0.4`, on Linux `nvidia-cuda-runtime==13.4.92`, and `nvidia-cudnn-cu13==9.27.0.42` (Azure feed `onnxruntime-cuda-13`) | NVIDIA CC ≥ 7.5, driver branch ≥ R580 |
  | `coreml` | built in, GPU EP | `CoreMLExecutionProvider`, macOS arm64 only | Apple Silicon |
  | `cpu` | built in | `CPUExecutionProvider` | – |

  `trt`, `openvino`, `qnn` and `vitisai` are reserved, each with a reason;
  `openvino` has only a CI test pack. `directml`, `amdgpu` and `migraphx` are field-test EPs
  ([ADR-Z5X7](../decisions/entries/Z5X7-field-test-state-and-directml.md);
  [ADR-XSE7](../decisions/entries/XSE7-amd-eps-in-the-field-test.md)). `ort_core` must equal the `onnxruntime` pin;
  `tools/ep_catalog.py --check` fails on drift. A pack outside its tested ORT versions is
  `untested-ort` and stays usable, with one warning line for each process.
- **EP options.** The catalog lists the allowed names and values. Each other option is refused
  ([ADR-NZK1](../decisions/entries/NZK1-ep-options-evidence.md)):

  | EP | Allowed | Default set of `recommend("performance")` |
  |---|---|---|
  | `cuda` | `prefer_nhwc` 0/1, `use_tf32` 0/1, `arena.max_mem` (positive bytes) | `prefer_nhwc=1` for fp16 only |
  | `trt-rtx` | `enable_cuda_graph` 0/1 | EP defaults and a catalog `nv_runtime_cache_path` |
  | `coreml` | `MLComputeUnits` `ALL`, `CPUAndGPU`, `CPUAndNeuralEngine`, `CPUOnly` | EP defaults |
  | `cpu` | none | `ORT_ENABLE_ALL`; intra-op threads `cpu_threads`, default half of the physical cores, at least 1 ([ADR-HB8Z](../decisions/entries/HB8Z-cpu-threads-run-parameter.md)) |

  `device_id` is refused for each EP: the device comes from the device map. `build_session()` sets
  threads and the graph optimization level as `SessionOptions` attributes, never as session config
  entries.
- **EP store and install** ([ADR-MF2R](../decisions/entries/MF2R-ep-store-install-and-certification.md)).
  The store is `platformdirs.user_data_dir("skellytracker", appauthor=False)/eps`, or
  `SKELLYTRACKER_EP_STORE`, with one folder `<pack_id>/<pack_ver>/` for each pack. `install()` uses the standard library. It downloads only after the
  user accepts the download, only `https`, with resume by byte ranges, the system proxy (no PAC file) and
  the system trust store. The sha256 against the lock is the gate. It refuses zip-slip and a path of
  240 characters or more (never `\\?\`), then moves the folder with one `os.replace`.
  `install(plan, from_dir=...)` is "Install from folder". `ensure_registered()` prepends the Windows
  DLL folders of the `cuda` pack to `PATH`, registers the library by path, and checks that
  `get_ep_devices()` holds the catalog `ep_name`.
- **Verification.** L0 present and current, L1 floors from `probe_host()` (the CUDA floor comes from
  the driver branch), L2 registers and lists the device (`spawn` child), L3 a probe Conv+ReLU model
  with each node on the target EP and the output within `l3_atol` of CPU. "Ready" means installed,
  current, registers and lists a device. The verification state only adds one warning line for each
  process ([ADR-D8DH](../decisions/entries/D8DH-sessions-errors-and-the-ready-rule.md)).
- **CLI `skellytracker-eps`** (and the poe task `setup-eps`): `status`, `recommend`, `install`, `verify`, `remove`, `gc`, `download`, `selftest` and `doctor`.
  `status` imports no `onnxruntime` and uses no network; `--json` has the schema
  `skellytracker.eps.status/1`, and `--format ini` is UTF-16LE with a BOM. `install` takes
  `--progress jsonl` and `--cancel-file` for the freemocap installer page. The test pack step of
  `selftest` passes on a host with no Intel device when the pack registers, and its detail says that
  the device list is not checked
  ([ADR-FQ9A](../decisions/entries/FQ9A-selftest-test-pack-on-a-host-with-no-intel-device.md)).
  No environment variable picks the EP or the device. Both CLIs use one exit-code table
  ([ADR-D8DH](../decisions/entries/D8DH-sessions-errors-and-the-ready-rule.md)):

  | Code | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
  |---|---|---|---|---|---|---|---|
  | Meaning | ok | failure | usage, refused key or option | EP not available | session not created | GPU memory exhausted | cancelled |
- **`build_session(model, *, execution_provider, ep_options=None, device_key=None, model_ref=None)`**
  returns the session and its `SessionReport`. `model` is bytes or a path. The steps: refuse a reserved or unknown key and each
  option that the catalog does not list, before ORT; check the core and the pack state; register;
  set `intra_op_num_threads=1` and `inter_op_num_threads=1` for a GPU EP;
  `session.record_ep_graph_assignment_info=1`; add a plugin EP with `add_provider_for_devices`,
  never `providers=[name]`; create with `enable_fallback=0`; warm up one run; check that the
  requested EP is the first provider and has at least one node. It calls the cached `probe_host()`
  only for a GPU EP ([ADR-9NW0](../decisions/entries/9NW0-ep-keys-options-and-failures.md) items 4
  and 5; [ADR-D8DH](../decisions/entries/D8DH-sessions-errors-and-the-ready-rule.md)).
  `SessionReport` gives the requested and the used EP, the pack, `ort_version`, the device
  (`device_key`, `gpu_uuid`), the sanitized `ep_options`, `artifact_sha256`, `nodes_by_ep`,
  `cpu_nodes`, `cpu_op_types`, `build_ns` and `warmup_ns`. `cpu_nodes` and `cpu_op_types` are a
  stable contract for the fp16 placement check
  ([ADR-EY4F](../decisions/entries/EY4F-acceptance-gate-checks-fp16-gpu-placement.md)).
- **Devices** ([ADR-P1F3](../decisions/entries/P1F3-hardware-probe-devices-and-multi-gpu.md);
  [ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md)). With no
  `device_key`, a session uses the GPU with the most VRAM that the EP lists; on a tie, the lowest
  PCI bus id. `run_devices(execution_provider, device=None)` (proposed name) gives `RunDevice`
  records (`device_key`, `gpu_key`, `name`, `pci_bus_id`, `vram_total_bytes`): the GPUs that pass
  the L1 floors, in that order, restricted by `device`. A `device` that is not such a GPU raises
  `EpUnavailableError`. The GPU set of a run is the GPUs that each GPU EP of its nodes lists. Stage
  1.10 splits the cameras across them and sizes batch k on each GPU from
  `free_vram(device) - vram_reserve_bytes`
  ([ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 4).
- **`recommend(form)`.** `accuracy` gives `cpu` with fp32 on each host. `performance` gives the first
  ready candidate of the first matching hardware class of the catalog, and names each skipped
  candidate with its reason, the device and the source row. NVIDIA CC ≥ 8.0 with R580 gives
  `trt-rtx`, then `cuda`; CC 7.5 with R580 gives `cuda`; below R580 gives `cpu` with a driver update
  offer; Apple Silicon gives `coreml`; each other host, also an NVIDIA GPU older than Turing, gives
  `cpu`. No benchmark runs on the host. `select_precision()` gives the default of
  [ADR-7NY2](../decisions/entries/7NY2-pipeline-form-graph-and-nodes.md) item 10; `coreml` is fp16
  first.
- **`detectors` and `pipelines`.** Their entries carry no EP state; `eps.status()` and
  `eps.recommend()` give it. `eps` gives the start check of
  [ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 7:
  the EP is ready and the catalog allows each option.
- **Errors.** `core/errors.py`: `EpRequestError(ValueError)` (exit 2), `EpUnavailableError` with the
  install hint (exit 3), `SessionCreationError(message, report)` (exit 4) and `VRAMExhaustionError`,
  also a `MemoryError` (exit 5). Each pickles. Stage 1.10 adds `MissingDependencyError`.
- **PyInstaller.** `skellytracker/_pyinstaller/` (outside `core/`) has the `pyinstaller40` entry
  points and a data-only `hook-skellytracker.py` that collects `**/*.yaml`. A metadata read of a
  fixed name is a literal `importlib.metadata.version("<name>")` call.

Ordered steps. Each step is one commit group of one PR. After each step, run
`uv run pytest -m "not video"`, the ruff command and `uv run python tools/run_checks.py`.

| # | Step |
|---|---|
| 1 | Dependencies of the stage; the test markers `gpu`, `ep_pack` and `pyinstaller` |
| 2 | `core/errors.py` |
| 3 | Records and skeletons of `system`, `metrics` and `_hardware`; the guard and freeze tests |
| 4 | Host readers and `probe_host()`, with an evidence entry for their costs |
| 5 | `probe_runtime()`, `probe_environment()`, `probe_loaded_libraries()` |
| 6 | `LiveSampler`, PDH and `free_vram(device)` |
| 7 | Catalog, lock, loader, `eps` records and `tools/ep_catalog.py` with its tests |
| 8 | `recommend()`, `select_precision()` and `run_devices()` |
| 9 | Store, download engine, `install()`, `gc()` and the path guard |
| 10 | `ensure_registered()` |
| 11 | Verification L2 and L3, and the device match |
| 12 | `build_session()` and `SessionReport` |
| 13 | The start check of stage 1.10 |
| 14 | CLI, console script, poe task and the exit-code table |
| 15 | `selftest` and the `ep_pack` CI job (the OpenVINO test pack; CoreML and CPU on macOS) |
| 16 | PyInstaller hook, entry points, fast tests and the slow frozen smoke job |
| 17 | The local GPU gate, with an evidence entry |
| 18 | Docs in ASD-STE100: `README.md`, `GPU_SETUP_GUIDE.md`, `skellytracker/AGENTS.md` |
| 19 | The status of this stage |

Open data (none of it blocks the gate): the facts of the table "Facts from other systems" above; the
proxy and trust store paths on Linux; Smart App Control on a Windows host, before 1.11.

Gate:

- The default suite passes offline with no GPU: the guard and freeze tests, the host readers on
  fakes, `recommend()` for each hardware class, `run_devices()` on two fake GPUs, the engine on a
  local `http.server` with a `Range` handler, and each CLI exit code. `build_session()` tests on
  generated ONNX models: an option that the catalog does not list, and `device_id`, raise `EpRequestError` before ORT; a missing pack raises
  `EpUnavailableError`; no session is built again on the CPU; a report with the requested EP not
  first or with 0 nodes raises `SessionCreationError`
  ([ADR-N6E8](../decisions/entries/N6E8-onnxruntime-1-30-on-each-os.md) item 7).
- The `ep_pack` job and the slow PyInstaller job pass. CI runs no real model
  ([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md) item 8).
- The local GPU gate on an NVIDIA host with CC ≥ 8.0 and a driver of R580 or later: after
  `skellytracker-eps install`, L3 passes for `cuda` and `trt-rtx`; `eps.build_session()` builds a
  session on each pack, and the node assignment shows the requested EP; each fp16 artifact of
  `yolox-person` and `rtmw-wholebody133` has `cpu_nodes` 0; `run_devices()` and
  `build_session(device_key=...)` work on the one GPU; a frozen smoke app installs `trt-rtx` in a
  fresh store and binds `NvTensorRTRTXExecutionProvider`.

### 1.4 Spec loader (was N1)

**Status: DONE (2026-11-16).** The spec loader `core/model_spec/` is beside the old `core/sidecar/`.

Not in this stage:

- The section [License and training data](../../skellyspecs/model-sidecars/common/license.md) is `draft`, so the
  `2.0.0` release (stage 2.5) also needs its graduation or its removal from the release.
- The bump of skellytracker to `2.0.0` and the SemVer pattern of `bumpver` in `pyproject.toml` are
  the work of the user. They are not items of this plan.

### 1.5 Spec processing (was N2)

**Status: DONE (2026-11-16).** The spec processing modules are in `core/detectors/processing/pre/`
and `core/detectors/processing/post/`, beside the old processing modules.

Not in this stage:

- Two golden tests are not written. They need parity outputs of OpenMMLab-Exporter that this
  repository does not hold: the host tensor of one image of the `yolox-person` parity set
  ([Normalization](../../skellyspecs/model-sidecars/pre/normalization.md#implementer-guidance)), and the mmpose
  scores of one RTMW crop
  ([SimCC decode](../../skellyspecs/model-sidecars/post/keypoint/decode-simcc.md#implementer-guidance)). The model
  gate of stage 1.9 runs the real exports.
- [`pre.resize.fit.yaml`](../../skellyspecs/model-sidecars/vectors/pre.resize.fit.yaml) keeps `unverified`, and each
  case names the new functions. A vector file has `verified_against` or `unverified` at the top,
  not the two. No exporter ran the cases. At stage 2.3, remove the case-level entries of the old
  functions `fit_preprocess` and `letterbox_preprocess`, with their adapters.
- **Run-time check IDs.** A vector case for a refused tensor or caller argument writes
  `{error: no-rule}`, because no validation rule can check that input
  ([ADR-TA0G](../decisions/entries/TA0G-vector-cases-and-reference-modules.md)). The new modules
  raise `ValueError` with no ID for these inputs. The implementation stage can give these run-time
  checks their own IDs, for example `C-<section-id>-<n>`. A sidecar before `vNEXT` that uses a
  feature that is "Not available." also gives `no-rule`. A rule `V-format.versioning-<n>` can
  replace that use. The user decides both.

### 1.6 Catalog and the `detectors` entry point (was N3)

**Status: DONE (2026-11-16), except the Open items below.** The catalog is
`core/detectors/catalog.py`, and `core/detectors/__init__.py` exports its API.

Open:

- **File locks.** On Windows, a model update or a refresh of a model source
  ([ADR-T0C1](../decisions/entries/T0C1-model-sources-and-user-sources.md)) closes the sessions
  first, or writes the new revision beside the old one.
- **Symlink test.** The test of a snapshot of symlinks did not run on the Windows host of this
  stage, because that host cannot make a symlink. Run it on Linux or macOS.
- **Static table.** The table names the old MediaPipe classes. The stage that adds the MediaPipe
  Holistic runner to the list adds its row. Stage 2.4 removes the rows of the deleted classes.

### 1.7 Standalone generic detectors (was N4)

**Status: DONE (2026-11-16), except the Open items below.** The generic detectors are in
`core/detectors/generic/`.

Open:

- **`selection: none` and `selection: top_k` (Part B): blocked.** These decodes are not written.
  Step 3 of the skill
  [`implement-sidecar-section`](../.claude/skills/implement-sidecar-section/SKILL.md) blocks each
  one, because the three conditions are true:
  - no reference example uses the section
    ([Models and sections](../../skellyspecs/model-sidecars/TRACEABILITY.md#models-and-sections));
  - [`post.object.selection.none.yaml`](../../skellyspecs/model-sidecars/vectors/post.object.selection.none.yaml) and
    [`post.object.selection.top_k.yaml`](../../skellyspecs/model-sidecars/vectors/post.object.selection.top_k.yaml)
    are `unverified`;
  - `specs/model-sidecar/reference/` has no module for them.

  Part B also asks for a real export for each new decode path. No export that this repository can
  read uses these modes. An exporter must give a reference implementation or a reference example
  first, through the model addition workflow. Then a later stage writes the decode and removes the
  section from `UNIMPLEMENTED_SECTIONS`. Until then, the catalog lists such a sidecar as
  unavailable, and the reason names the section. The `decode` step of
  [`post.object.decode`](../../skellyspecs/model-sidecars/post/object/decode.md) stays `partial`.
- **`post.keypoint.decode.coordinate` and `post.keypoint.bottom_up`: blocked.** The same step
  blocks them: no reference example, no vector file and no reference module. A model with both
  roles has no generic detector. An exporter must give a reference implementation or a reference
  example first, for example with a one-stage pose model or a model with a `keypoint_coordinates`
  output. The two first models of stage 1.9 and the RTMPose models of stage 2.2 do not use these
  sections.
- **Cache of generated artifacts: no cache.** The host keeps no generated artifact. Each session
  start with an other batch converts again, in memory. The conversion takes at most about 1 s,
  against a session start of 0.3 s to 4.8 s
  ([ADR-GPW6](../decisions/entries/GPW6-model-gate-of-the-first-models.md) items 9 and 10). Examine
  the cache again only on a new measurement.
- **Operating systems.** The detector tests ran only on Windows. CI runs them on Linux and macOS.
- **Real exports.** No test of this stage runs a real export. Stage 1.9 runs `yolox-person` and
  `rtmw-wholebody133` at the detector level.
- **Stale guidance.** The implementer guidance of `common.batch_conversion`,
  `common.sizes_and_artifacts` and `format.versioning` still names the old code. A guidance edit
  is a spec edit of its own.

### 1.8 MediaPipe Holistic runner

**Status: DONE (2026-11-16).** This stage is new ([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md) item 4). It needs only 1.1 and 1.2, so it can run
in parallel with 1.3 to 1.7. The runner `HolisticRunner` is in `core/detectors/mediapipe_holistic.py`.
The runner and the old MediaPipe detectors close their landmarkers from the garbage collector on a
new thread ([ADR-X6S9](../decisions/entries/X6S9-mediapipe-close-from-the-garbage-collector.md)).
The runner gives the score 1.0 to a found hand or face point, which has no MediaPipe visibility,
and a present row when Holistic finds at least one part
([ADR-Y7C3](../../skellyspecs/tracker-pipelines/decisions/entries/Y7C3-mediapipe-score-without-visibility-and-holistic-present-row.md)).

### 1.9 The first new models (was N5)

**Status: DONE (2026-11-16), except the Open items below.** This stage replaces M10a and M10b. The
two first models are in `core/model_zoo/`, and they pass the model gate at the detector level
([ADR-GPW6](../decisions/entries/GPW6-model-gate-of-the-first-models.md)).

Open:

- **The `parity/` folder.** [Reference files](../../skellyspecs/model-sidecars/model-addition-workflow/parity.md#reference-files)
  gives the format and the gate ([ADR-T41E](../decisions/entries/T41E-reference-files-of-a-model-bundle.md)).
  The re-exported bundles of `yolox-person` and `rtmw-wholebody133` have `parity/` folders. Their
  byte copies are in `skellytracker/tests/sidecar/fixtures/parity/`. One item is open before the
  pre-release of 1.11: a tool in `tools/` runs the gate on the reference files, with tests. The
  tool counts the rows that only one side keeps. The image list is a stop-gap until freemocap makes
  its recording.
- **Operating systems and CI.** The gate ran only on Windows. CI holds no ONNX file, so no CI job
  runs a real export. CI runs no real model before the 2.0.0 pre-release: the gate on the reference
  files runs on a developer system, and its result is evidence
  ([ADR-XM9C](../decisions/entries/XM9C-rulings-of-2026-11-23-on-ci-models-frames-and-upstream-reports.md) item 1).
- **Export error on `trt-rtx`.** The raw SimCC difference from the upstream output is larger on
  `trt-rtx` than on `cuda`, up to 1.47 for `x-384` fp16
  ([ADR-GPW6](../decisions/entries/GPW6-model-gate-of-the-first-models.md) item 8). The measured
  gate of the exporter still passes.

### 1.10 The pipeline API (was P)

**Status: DONE (2026-11-16), except the Open items below.** It needs 1.3 (`eps.build_session()`), 1.7, 1.8, 1.9 and the pipeline spec
([`tracker-pipelines/`](../../skellyspecs/tracker-pipelines/README.md)). It builds `core/pipelines/` and
`core/pipelines/_runtime/` beside the old `core/tracker/`. The old run code does not change
([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 1).

Done:

- `core/pipelines/` has the config model, the loading, the export, the catalog, the load checks,
  the executor, the eleven node types, the sessions, the warnings, the timing, the taps,
  `set_params`, `to_canonical`, the annotator `annotate`, and the commands `run`, `validate` and
  `nodes`. The two built-ins are in `core/model_zoo/pipelines/`.
- The gate ran on the Windows test host: `tools/run_checks.py` passes, and the video tests pass.
  The tests of `tests/pipelines/` cover each part of the gate list. The
  package glue nodes pass the glue vectors. The aggregator output passes
  `skellybench.schema.validate_timing`, in a run with skellybench installed for that run. The
  built-in `yolox-rtmw-wholebody` runs with the real models on the CPU EP, `cuda` and `trt-rtx`.
- Parity test A passes on each of the 200 frames of the fixture. Report B ran on the CPU EP and on
  `cuda` ([ADR-7E4Z](../decisions/entries/7E4Z-box-parity-of-the-built-in-with-sfn26.md)).
- The typed error of a refused call is `CallRefusedError`. A call on a closed run raises
  `RunClosedError`. Each run has one lock: the calls on one run are serial, and `close()` waits for
  the call that runs. The user confirmed the names on 2026-11-16
  ([ADR-0YNA](../decisions/entries/0YNA-public-names-standard-and-four-renames.md)). The thread
  rules are in [Running](../../skellyspecs/tracker-pipelines/running.md#behaviour) item 12 ([ADR-75K2](../decisions/entries/75K2-unclear-places-of-the-pipeline-spec.md) item 5).
- `check_pipeline` gives the load warnings and `needs_execution_provider`, in a `PipelineCheck`.
  `PipelineEntry` also has `needs_execution_provider`. The user confirmed these names on 2026-11-16
  ([ADR-0YNA](../decisions/entries/0YNA-public-names-standard-and-four-renames.md)).

Open:

- **Batch k.** In 2.0.0, k is 1 on each GPU, and the run uses `vram_reserve_bytes` only in the
  weights of the camera split ([Running](../../skellyspecs/tracker-pipelines/running.md#behaviour) item 4; [ADR-75K2](../decisions/entries/75K2-unclear-places-of-the-pipeline-spec.md) item 1). A
  later version lets a `video` or `image` call carry k frames for each camera (user, question K2 of
  2026-11-16: agreed, after 2.0.0). k for each GPU then comes from
  `k = min(k_max, floor((F − R − Q) / P))`. `F` is the free VRAM at start. `R` is the VRAM reserve.
  `P` is the VRAM of the sessions whose batch grows with k. `Q` is the VRAM of the other sessions.
  A build at k = 1 measures `P` and `Q`. This work first needs a VRAM measurement on `cuda` and on
  `trt-rtx` at several batches.
- **Cameras on two or more GPUs.** The split by VRAM of
  [ADR-AMF7](../decisions/entries/AMF7-camera-split-by-vram.md) is built and has tests on fake
  GPUs. No run on a host with two GPUs verified it. The timing header does not record the cameras
  of each GPU.
- **Timing names.** [Timing](../../skellyspecs/tracker-pipelines/timing.md#fields) does not fix the form of `batching`, and
  the rules of the aggregator for `images_per_second` and for two model nodes.
- **Run gate of a pipeline bundle.** `verify` runs the load checks. The run gate and its tolerance
  are not built: no text gives the files of `run/`, the comparison or the tolerance, and
  [ADR-AD33](../decisions/entries/AD33-bundles-are-untrusted-input.md) item 4 lets the session run
  an ONNX file of a bundle only in `batch`.
- **Other port types.** A start refuses an output or a tap of the port type `image` or `tensor`,
  and a tap of a `3d` keypoints port. Their values and file forms are not fixed.
- **Taps.** `V-pipeline.taps-4` checks only that each line names an image of the run, because a
  padding row has no line. A replay compares the `used_ep` of the tap with the requested EP of a
  node that does not run. The COCO fields of a line that no text fixes follow the COCO result form,
  with the point score as the third number of a keypoint.
- **Export.** The resolved export does not write the `object.decode` fields of the sidecar. The
  export as written adds `sidecar_sha256`.
- **The reference model.** `core/pipelines/config.py` has the code of
  `tracker-pipelines/reference/pipeline_config.py` of `../skellyspecs`, and the reference file stays, because the spec
  text and `tools/make_pipeline_schema.py` name it. A doc test keeps the schema of the package
  model equal to the committed schema.
- **Webcam demo.** `python -m skellytracker --pipeline <key>` runs the new path. With no
  `--pipeline`, the command runs the old demo. The user decides when the default changes.
- **Models that the package does not run.** A load refuses a `bottom_up` model, a model with both
  roles and a selection mode that is not `nms`.
- **Investigations.** The VRAM cost of two runs that overlap, the frame drops in `live` and
  MediaPipe LIVE_STREAM are not measured.
- **Operating systems and CI.** The gate ran only on Windows. CI holds no ONNX file, so the tests
  of the built-in with the real models skip in CI. The demo did not run on a camera.

The items of the stage:

This stage implements the node types of the pipeline spec. Use the skill
[`implement-pipeline-node`](../.claude/skills/implement-pipeline-node/SKILL.md) for each node type
([ADR-Y753](../decisions/entries/Y753-pipeline-templates-glue-vectors-and-taps-flag.md) item 2).

- **Config.** Move `PipelineConfig` and the node configs, with the union keyed on `type`, from
  `specs/pipeline/reference/pipeline_config.py` into `core/pipelines/config.py`. Add a doc test that
  checks that the committed `specs/pipeline/pipeline.schema.json` agrees
  ([ADR-3SF2](../decisions/entries/3SF2-pipeline-spec-and-node-workflow.md) item 3). Add load,
  export and the load checks
  ([ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 7). The export writes only the
  params that a config sets, so that a written config validates again
  ([ADR-97X9](../decisions/entries/97X9-pipeline-instance-rows-prev-types-and-refused-calls.md) item 10). Each file has the
  required `source:` field, and its key is `<pipeline_id>@<source.name>`
  ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 2). Pipelines use
  the sidecar catalog key rules: the newest version wins, `<key>==<version>` pins, and
  `skellytracker` is reserved ([ADR-88WQ](../decisions/entries/88WQ-sidecar-vocabulary.md) item 7).
- **Discovery.** Read `*.pipeline.yaml` in `core/model_zoo/pipelines/` and in
  `<user root>/pipelines/` ([ADR-7NY2](../decisions/entries/7NY2-pipeline-form-graph-and-nodes.md)
  item 2). `list_pipelines()` gives the load result, the availability and the warnings.
- **Executor.** The executor of `_runtime/` has these parts
  ([ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md)):
  - the DAG order and `@prev`;
  - the empty-input rule: an empty required input stops a node, and an empty optional input does
    not ([Graph](../../skellyspecs/tracker-pipelines/graph.md#behaviour));
  - the instance rows, with point names `<group>/<point>`, and the canonical `point_names`, `groups`
    and `edges` of the output schema ([Graph](../../skellyspecs/tracker-pipelines/graph.md#behaviour) item 7;
    [Outputs](../../skellyspecs/tracker-pipelines/outputs.md#fields);
    [ADR-4MP6](../decisions/entries/4MP6-pipeline-point-groups-and-canonical-form.md));
  - the running modes `image`, `video` and `live`;
  - the batch: `video` and `image` batch to k × cameras, `live` batches to the camera count, and a
    node that takes ROIs batches to that batch × the `I` of its instance source. `start_pipeline`
    takes `camera_ids`;
  - the batch conversion of each artifact at start, and the padding of a missed frame or crop, with
    its result dropped;
  - the batch rule of a stateful pipeline and its warning `batch_limited_by_state`;
  - the session sharing inside one run: the nodes with the same artifact SHA-256, batch, EP key, EP
    options and device share one session; no session is shared between runs ([ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 6);
  - `node_ran` in the result of each camera, a `dict[str, bool]` with one key for each inference
    node: true when the node did an inference on the frame of that camera in this call, also with
    `timing` off ([Outputs](../../skellyspecs/tracker-pipelines/outputs.md#behaviour) item 8;
    [ADR-Q5BN](../decisions/entries/Q5BN-node-ran-in-the-camera-result.md)). The delivered `boxes`
    carry it as `detector_ran` ([Outputs](../../skellyspecs/tracker-pipelines/outputs.md#behaviour) item 10;
    [ADR-9HTX](../decisions/entries/9HTX-pipeline-node-and-port-redesign.md) item 16).
- **Time.** Each output, timing event and tap row has `frame_index`. The `timestamp_ms` of a frame
  (a float), its `video` fallback with the run parameter `fps` (default 30.0) and the `live` rule
  are in [Running](../../skellyspecs/tracker-pipelines/running.md#behaviour) item 2. Give the typed error of a refused call a name
  in the API ([Running](../../skellyspecs/tracker-pipelines/running.md#behaviour);
  [ADR-97X9](../decisions/entries/97X9-pipeline-instance-rows-prev-types-and-refused-calls.md) item 9).
- **`onnx_model` node.** The node type `onnx_model` was `detector` ([ADR-9PDQ](../decisions/entries/9PDQ-pipeline-renames-and-the-run-ep.md) item 1). It wraps the generic detectors of stage 1.7. A node with a top-down keypoint model
  has a `rois` input. A node with a `bottom_up` model or an object detector has no `rois` input
  ([ADR-GKD1](../decisions/entries/GKD1-estimator-type-says-the-crop.md) item 4). Its decode param
  is `object_decode` ([ADR-88WQ](../decisions/entries/88WQ-sidecar-vocabulary.md) item 7). NMS runs in
  NumPy on the CPU, in the `processing/post/` decode of stage 1.5
  ([ADR-8F6E](../decisions/entries/8F6E-nms-runs-in-numpy-on-the-cpu.md)). `post_nms_top_k` applies to the final rows
  ([ADR-7NY2](../decisions/entries/7NY2-pipeline-form-graph-and-nodes.md) item 9). The gate is
  [`post.object.selection.nms`](../../skellyspecs/model-sidecars/vectors/post.object.selection.nms.yaml).
- **Class and instance score.** A `detections` value has `class_index` `(I,)`, with -1 for a
  padding row. The output schema and `tap.json` give `class_names`, the `object.classes` of the
  model. Each `keypoints` and `roi` value has `instance_score` `(I,)`. The instance source sets it:
  the detection score of the row, or 1.0 from `mediapipe_tasks`. Each other node copies it from its
  input row, and `merge` copies it from its `target` input. A row that a node keeps from `@prev`
  keeps its score. A padding row has 0
  ([ADR-6DKT](../../skellyspecs/tracker-pipelines/decisions/entries/6DKT-instance-rows-carry-class-and-score.md) items 1 and 2).
- **Canonical form.** `to_canonical(keypoints_value, groups)` in `core/pipelines/` takes the groups
  of the port and gives `point_names` (the `point_names` of the output schema), `xy` `(I, C, 2)`,
  `z` `(I, C)` only for a `3d` output, `score` `(I, C)`, `present` and `instance_score` `(I,)`, and
  the passthrough groups as `{name, start, count, landmark_schema}` in the canonical columns. The
  run calls it for the outputs `wholebody` and `holistic`
  ([ADR-9HTX](../decisions/entries/9HTX-pipeline-node-and-port-redesign.md) items 14 and 15). It applies
  [Canonical mapping](../../skellyspecs/model-sidecars/post/keypoint/canonical-mapping.md#behaviour) to the groups of
  each node or slot. The groups of one schema with two or more groups come from one node. A group of
  a schema with one group stands alone. No pipeline param selects the form
  ([ADR-4MP6](../decisions/entries/4MP6-pipeline-point-groups-and-canonical-form.md) item 7). Test
  it on `COCO_WholeBody`: 137 names, `feet` gives no column, and a missing `left_hip` makes
  `hips_center` missing.
- **`mediapipe_tasks` node.** One node with `variant: body | hand | face | holistic`. It wraps the
  Holistic runner of 1.8, with its timestamp fix and its safe close, and calls the Tasks
  landmarkers directly for the other variants. It uses the MediaPipe assets ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 4). Its
  params are `min_detection_score`, `min_presence_score`, `min_tracking_score` and `size`
  ([ADR-88WQ](../decisions/entries/88WQ-sidecar-vocabulary.md) item 7). It has no reset and no back-off ([ADR-6JWJ](../../skellyspecs/tracker-pipelines/decisions/entries/6JWJ-mediapipe-video-landmarker-does-not-stick.md)).
  Holistic is single person, so its `max_instances` is 1. Its output has `geometry: 3d` and
  `depth_unit: pixel` ([ADR-6DKT](../../skellyspecs/tracker-pipelines/decisions/entries/6DKT-instance-rows-carry-class-and-score.md) item 6). In v2 it has no ROI input and no face blendshapes.
  It makes the groups of [MediaPipe Tasks](../../skellyspecs/tracker-pipelines/nodes/mediapipe_tasks.md#behaviour), each with
  a null `landmark_schema` until stage 2.2
  ([ADR-4MP6](../decisions/entries/4MP6-pipeline-point-groups-and-canonical-form.md) item 2).
- **Glue nodes.** `boxes_from_points`, `hold_boxes`, `gate`, `first_of`, `assign_keypoints`,
  `merge`, `flag_when`, `smooth_keypoints`, `smooth_boxes` and `redetect_trigger`
  ([ADR-7NY2](../decisions/entries/7NY2-pipeline-form-graph-and-nodes.md) item 6). The node type
  `hold_boxes` was `roi_hold` and before that `roi_tracking`, and `redetect_trigger` was `redetect`
  ([ADR-9PDQ](../decisions/entries/9PDQ-pipeline-renames-and-the-run-ep.md) item 2). The port
  types `roi` and `detections` are now one port type `boxes`; `boxes_from_points` was
  `roi_from_points`, and `smooth_boxes` was `smooth_roi` ([ADR-2RWC](../decisions/entries/2RWC-one-boxes-port-type-and-node-descriptions.md)).
  - [`assign_keypoints`](../../skellyspecs/tracker-pipelines/nodes/assign_keypoints.md) is the `merge` node of the first
    form, with a new name ([ADR-9HTX](../decisions/entries/9HTX-pipeline-node-and-port-redesign.md)
    item 12). It takes `target` keypoints and `source` keypoints of any instance source, with one
    group. The assignment of the source rows to the slots has the most
    pairs, then the smallest total anchor distance, within the required `max_distance`. A slot with
    the name of a target group replaces it through the canonical names; another slot adds a group.
    `map` then replaces single target points
    ([ADR-KW76](../decisions/entries/KW76-merge-replace-add-and-hungarian-match.md)).
  - [`merge`](../../skellyspecs/tracker-pipelines/nodes/merge.md) joins the parts `left_hand`, `right_hand` and `face` to
    `body`, row for row, in the layout of `format`. The node type `concat` is removed
    ([ADR-9HTX](../decisions/entries/9HTX-pipeline-node-and-port-redesign.md) items 11 and 12).
  - `smooth_keypoints` refuses a timestamp that does not increase. It has `reset_after_ms` and no
    miss counter.
  - [`boxes_from_points`](../../skellyspecs/tracker-pipelines/nodes/boxes_from_points.md) takes an empty `points`: it then uses
    each present point of the input. It has the optional inputs `previous_boxes` and
    `reference_boxes`, and the size floors `min_previous_ratio`, `min_reference_ratio` and
    `min_size_px` of its step 10 ([ADR-RA0E](../decisions/entries/RA0E-built-in-box-behaviour-of-sfn26.md) items 2 and 3).
  - [`redetect_trigger`](../../skellyspecs/tracker-pipelines/nodes/redetect_trigger.md) has the check `box_missing`
    ([ADR-RA0E](../decisions/entries/RA0E-built-in-box-behaviour-of-sfn26.md) item 4).
  - [`smooth_boxes`](../../skellyspecs/tracker-pipelines/nodes/smooth_boxes.md) has the filters `ema` and `one_euro`. The filter
    `one_euro` acts on the two corners, uses `timestamp_ms`, starts again after a gap of more than
    `reset_after_ms`, and clears the state of a row that is not present
    ([ADR-RA0E](../decisions/entries/RA0E-built-in-box-behaviour-of-sfn26.md) item 5).
- **Sessions.** Build each ONNX session with `eps.build_session()`
  ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 5). `start_pipeline` takes `execution_provider=None`, `ep_options`, `device` and `vram_reserve_bytes`, and checks `V-pipeline.running-8` and `V-pipeline.running-9` ([ADR-9PDQ](../decisions/entries/9PDQ-pipeline-renames-and-the-run-ep.md) item 4). An `onnx_model` node takes
  `execution_provider` and `ep_options` ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 1; [ADR-9NW0](../decisions/entries/9NW0-ep-keys-options-and-failures.md) item 2). The timing `execution` block gives `cpu_nodes` and
  `cpu_op_types` ([ADR-9NW0](../decisions/entries/9NW0-ep-keys-options-and-failures.md) item 5).
- **Warnings.** `PipelineWarning`, `PipelineRun.warnings`, `on_warning` and `MissingDependencyError`
  ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) items 6 and 7). The warning `ep_partial_placement` fires one time for each session
  with nodes on the CPU EP ([ADR-9NW0](../decisions/entries/9NW0-ep-keys-options-and-failures.md) item 5).
- **Timing.** The timing events, the header, the derive helpers and the skellybench aggregator in
  `core/pipelines/timing.py` ([ADR-Q59W](../decisions/entries/Q59W-pipeline-timing-and-taps.md)
  items 1 to 4; [ADR-0WTV](../decisions/entries/0WTV-system-metrics-and-pipeline-timing-helper.md)
  item 2).
- **Taps.** The tap actions `record` and `replay`
  ([ADR-Q59W](../decisions/entries/Q59W-pipeline-timing-and-taps.md) item 5). Each JSONL line has
  `row`, its row index. A `boxes.jsonl` line writes `class`, the class name, in place of
  `category_id`. A `keypoints.jsonl` line and a `boxes.jsonl` line write `score`, the
  `instance_score` of the row. A tap applies no rescoring. A replay puts each line in its row, and
  refuses a bad `row` (`V-pipeline.taps-6`) and an unknown `class` (`V-pipeline.taps-7`)
  ([ADR-6DKT](../../skellyspecs/tracker-pipelines/decisions/entries/6DKT-instance-rows-carry-class-and-score.md) items 3
  and 4).
- **Other port types.** The value of an output or a tap of the port type `image` or `tensor` is not
  fixed ([Outputs](../../skellyspecs/tracker-pipelines/outputs.md#behaviour)). Fix it before the first output of such a port.
- **CLI.** `run` with the COCO form
  ([ADR-Q59W](../decisions/entries/Q59W-pipeline-timing-and-taps.md) item 6), `validate` and `nodes`
  ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 9). Stage 1.6 gives
  `detectors` and `describe`. `run` takes `--ep <key>`, `--ep-option <name>=<value>`, the repeatable `--device <key>`
  ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 1) and `--taps <dir>`
  ([ADR-Y753](../decisions/entries/Y753-pipeline-templates-glue-vectors-and-taps-flag.md) item 3). It uses the exit-code table of
  [ADR-D8DH](../decisions/entries/D8DH-sessions-errors-and-the-ready-rule.md) item 2, and exits with 3 when an EP is not available, 4 when a session was not created and 5 when the GPU memory is
  exhausted ([ADR-9NW0](../decisions/entries/9NW0-ep-keys-options-and-failures.md) items 2 and 6). With no
  `--ep`, `run` uses `eps.recommend("performance")` and prints the chosen EP and its options
  ([ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 8). It does this only when the run must give an EP
  ([Running](../../skellyspecs/tracker-pipelines/running.md#behaviour) item 7; [ADR-9PDQ](../decisions/entries/9PDQ-pipeline-renames-and-the-run-ep.md) item 4).
- **Node catalog.** `list_node_types()`, the tool that makes the spec table of each node type, and
  its doc test ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 9).
- **Webcam demo.** `output_schema` gives `edges` for each output, from the sidecar
  `keypoint.overlay` or the MediaPipe YAML files. Port `python -m skellytracker` to `start_pipeline`
  in `live` mode with `--pipeline <key>`, and the default EP of [ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 8 when the run must give an EP ([ADR-9PDQ](../decisions/entries/9PDQ-pipeline-renames-and-the-run-ep.md) item 4). One generic
  annotator draws each output
  ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 8).
- **Pipeline bundles.** Copy each contributed pipeline of `specs/pipeline/examples/` that has an
  entry in `specs/pipeline/inventory.yaml` to `core/model_zoo/pipelines/`. Add the load checks of
  [ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 7 and a run gate on
  `run/` to `verify` of `tools/intake_bundle.py`, and set the tolerance
  ([ADR-271H](../decisions/entries/271H-pipeline-bundles.md) item 3).
- **Built-ins.** Copy `yolox-rtmw-wholebody` and `mediapipe-holistic-tasks` from
  `specs/pipeline/examples/` to `core/model_zoo/pipelines/`
  ([ADR-3SF2](../decisions/entries/3SF2-pipeline-spec-and-node-workflow.md) item 2;
  [ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 3).
  The spec examples pin no `sidecar_sha256`. The copy adds the `sidecar_sha256` of each `onnx_model`
  node, because a shipped file must have it
  ([ADR-7NY2](../decisions/entries/7NY2-pipeline-form-graph-and-nodes.md) item 10).
  `yolox-rtmw-wholebody` is a stateful pipeline. It follows the box behaviour of the skellytracker
  branch `sfn26` with the early redetect of 03b9c1dc, and it gives the smoothed crop box as the
  output `boxes`, with `xyxy` and `detector_ran` ([ADR-RA0E](../decisions/entries/RA0E-built-in-box-behaviour-of-sfn26.md) items 1 and 6;
  [ADR-9HTX](../decisions/entries/9HTX-pipeline-node-and-port-redesign.md) item 16;
  [ONNX model node](../../skellyspecs/tracker-pipelines/nodes/onnx_model.md#authoring-guidance)).
- **Box parity of the built-in.** This stage makes the reference recording for
  `yolox-rtmw-wholebody` ([ADR-RA0E](../decisions/entries/RA0E-built-in-box-behaviour-of-sfn26.md)). The
  working branch has neither the One Euro box filter nor the early redetect, so a script gets the
  values from the old code:
  - The script is in `decisions/scripts/`, with a patch file beside it. It makes a temporary clone
    outside the repository at the skellytracker commit 2d356a6c (branch `sfn26`). It applies the
    patch: the early redetect of 03b9c1dc, ported by hand (`BBoxPolicy.needs_recovery`,
    `StageState.needs_redetection`, its use in `should_redetect` and in `DetectionStage`).
  - It runs `human_tracker_config(preset="rtmpose", video_fps=30.0)` on the test recording with
    one camera and `timestamp_ms = frame_index × 1000 / 30`. The recording must hold frames with
    no person. If it holds none, the script blanks a run of frames.
  - It writes one fixture with, for each frame: `detector_ran`, the YOLOX box when the detector
    ran, the keypoints with their scores, the smoothed box before the clip, and
    `bounding_boxes[0]`. The values are float64. The script needs the old models, so it runs in
    this stage and not before.
- **Multi-person.** A pipeline can have more than one row (`I > 1`). But a row has no identity
  across frames, and each `track_ids` value is -1, until an `associate` node exists
  ([ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 1). The temporal nodes
  filter row `i`, which can be another person on the next frame. Thus v2.0.0 tracks one person: the
  load refuses a temporal node or an `@prev` input with `I` > 1 (`V-pipeline.graph-11`;
  [ADR-TH8E](../decisions/entries/TH8E-one-person-in-v2.md)). "Later" holds the multi-person work.
- **Investigations.** Read `SharedSessionPool` and `TrackerLease` in the freemocap development-streaming
  work: what freemocap needs (a lease for each stream, the lifetime, thread safety). freemocap
  realtime already runs one pipeline with all cameras. Runs that overlap in time, for example
  realtime and posthoc, share no session: measure the VRAM cost and decide with freemocap whether it
  schedules the runs or accepts the cost ([ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 6). Study frame drops in `live` mode: a latest-frame mailbox, a count of
  dropped frames, a `drop` timing span and MediaPipe LIVE_STREAM.
- **Params during a run (the last step).** `PipelineRun.set_params(node_id, params)` and the error
  `SetParamsRefusedError` ([Running](../../skellyspecs/tracker-pipelines/running.md#behaviour) item 11, `V-pipeline.running-10`;
  [ADR-N5BM](../decisions/entries/N5BM-set-during-run-and-set-params.md)). The run reads the mark
  `set_during_run` of each param from the reference model. A change applies from the next call and
  resets no node state.
- Gate: tests on generated ONNX models for each node type, the load checks, the empty-input rule,
  the empty-input rules, the instance rows with `class_index` and `instance_score`, `@prev`,
  the stateful batch rule and its warning, `ep_partial_placement`, the CLI exit codes, the default EP, `V-pipeline.running-8`, `V-pipeline.running-9`, each refusal of
  `V-pipeline.running-10` and a change that applies from the next call, and record and replay with `row`. A
  test of `node_ran`: true when the detector ran and found nobody; false for an empty required
  input, a replayed node and a padded item; present with `timing` off. The
  package glue nodes pass the glue vectors. The aggregator output passes
  `skellybench.schema.validate_timing`. `mediapipe-holistic-tasks` runs and gives the expected point
  sets. Box parity of `yolox-rtmw-wholebody` ([ADR-RA0E](../decisions/entries/RA0E-built-in-box-behaviour-of-sfn26.md)):
  - Parity test A, the box logic. The test runs the graph of `yolox-rtmw-wholebody` on the fixture
    of "Box parity of the built-in", with the two `onnx_model` nodes replaced by the recorded YOLOX
    boxes and keypoints, and with the same timestamps. `node_ran` of the node `person` and
    `detector_ran` of the output `boxes` must equal the recorded `detector_ran` on each frame.
    `boxes.xyxy` must agree with the smoothed box before the clip within 1e-6 px. The clip of
    `boxes.xyxy` to whole pixels must give the same integers as `bounding_boxes[0]`.
  - Report B, end to end. A run of the built-in with the real models, in fp32, against the
    fixture: the count of frames where the flag differs, the IoU of `boxes.xyxy` and the distance
    of the points with a score of 0.4 or more on both sides. It is a report, with no pass limit on
    the keypoints: the crop pixels, the re-exported models, the points below 0.4 and the confidence
    of a carried box differ ([ADR-RA0E](../decisions/entries/RA0E-built-in-box-behaviour-of-sfn26.md),
    Consequences).

### 1.11 Checkpoint: the 2.0.0 pre-release

**Status: STARTED.** The GPU preprocess graph and the JPEG frame input are done. The pre-release is
not published.

- It comes after 1.10 and before any deletion ([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md) item 5). The old and the new code are side by
  side.
- Publish a skellytracker pre-release of `2.0.0` that loads `"2.0.0"` sidecars and runs a sidecar
  model with no hand-written detector. Record it as
  [ADR-6GE2](../decisions/entries/6GE2-spec-version-follows-skellytracker.md) gives.
- From this release, each exporter pins it as its ONNX host ([ADR-6J8E](../decisions/entries/6J8E-exporters-run-released-skellytracker.md) item 1). Set the version of
  the pin in the exporter kit (0.3).
- In the workflow and the skills, delete each current rule that a rule with the marker "From the
  2.0.0 pre-release" replaces, and remove the markers (0.1).
- Move the `--write` and `--check` commands of `tools/sidecar_refs.py` into the package as a
  command, and keep a thin wrapper in `tools/`
  ([`format.composition`](../../skellyspecs/model-sidecars/format/composition.md#implementer-guidance)). In the same
  step, change the commands of
  [`source` and hashes](../../skellyspecs/model-sidecars/model-addition-workflow/validation-and-publishing.md#source-and-hashes).
  The move waits for this stage, because the tool must run without `skellytracker` until the
  exporters pin the pre-release
  ([ADR-6J8E](../decisions/entries/6J8E-exporters-run-released-skellytracker.md) item 1).
- The keypoint score map
  ([Keypoint score map](../../skellyspecs/model-sidecars/post/keypoint/score-map.md#implementer-guidance);
  [ADR-F067](../../skellyspecs/model-sidecars/decisions/entries/F067-simcc-score-map.md)). The generic keypoint
  detector gives the mapped score as `scores` and the decode score as `raw_scores`. The pipeline
  result gives them as `score` and `raw_score`
  ([ADR-PX6Z](../decisions/entries/PX6Z-keypoint-raw-score-in-the-pipeline-result.md)). One item is
  open: a golden test of the mapped score of one RTMW crop in
  `skellytracker/tests/sidecar/test_rtmw_sidecar.py` (part 6 of the proposal). It needs the mmpose
  scores of one crop, which this repository does not hold.
- The GPU preprocess graph. Done (2026-11-18)
  ([Interpolation](../../skellyspecs/model-sidecars/pre/interpolation.md#implementer-guidance);
  [ADR-J1HK](../../skellyspecs/model-sidecars/decisions/entries/J1HK-resize-pixel-tolerance.md);
  [ADR-W4NW](../decisions/entries/W4NW-gpu-preprocess-of-a-model-node-and-its-cpu-warning.md)). A new module under
  `core/detectors/processing/pre/` builds the resize step and the normalization as ONNX nodes for
  one sidecar, one size and one precision, from `gpu_preprocess_graphs.py`. `preprocess_image`
  stays the CPU reference path. The package uses the graph on `cuda` and `trt-rtx` only where it
  meets the resize limit of `pre.resize.interpolation`. `interpolation: area`, `nearest` with
  `affine_crop`, and `compute_dtype: float32` with `linear` or `cubic`, run on the CPU reference
  path with the warning `preprocessed_on_cpu`, one time when the session opens. A check
  `within_resize_limit` in `pre/resize_interpolation.py` implements `resize_difference` of the
  reference module, and the 13 `check_resize` cases run through it. A test without a GPU compares
  the graph on the CPU EP with `resize_image` within the limit. A test with the marker `gpu` does
  the same on each installed NVIDIA EP pack. A test checks each warning. `nearest` with `fit`
  uses index tables from `cv2.warpAffine`, and it gave a difference of 0 at each measured scale.
- The JPEG frame input
  ([JPEG frames](../../skellyspecs/tracker-pipelines/running.md#implementer-guidance);
  [ADR-P245](../../skellyspecs/tracker-pipelines/decisions/entries/P245-jpeg-frame-input.md);
  [ADR-88ZB](../decisions/entries/88ZB-gpu-jpeg-decoder-component-of-the-ep-catalog.md)). The steps,
  in this order:
  - S1: Done (2026-11-18). The JPEG input on the CPU, for each EP: `core/decode/cpu.py`, the frame
    field `rotation_deg`, and the rules `V-pipeline.running-12` and `V-pipeline.running-13`.
  - S4: Done (2026-11-18). The GPU decoder as the catalog component `gpu-jpeg-cu13` of `cuda` and
    `trt-rtx`, with `PackStatus.jpeg_decoder`.
  - S5: Done (2026-11-18). The GPU decode in `core/decode/nvidia.py`: a decoder limited to nvJPEG,
    the EXIF orientation off, a private CUDA stream and the wait for the decode, and the turn.
  - S6: Done (2026-11-18). The wiring: the `DecodedFrame` type of `core/decode/frame.py` for
    `frame.image`, the frame stage of the run, the CPU fallback of the run with the warning
    `jpeg_decoded_on_cpu`, the IO binding of the preprocess output to the model session, and the
    close order: bindings, decoded frames, sessions, decoder, stream.
  - S7: Done (2026-11-18). The spans `frame.decode` and `frame.upload`.
  - S8: Measured (2026-11-18). The result against "Cost of the detector preprocess" is in the root
    [open-work.md](../decisions/open-work.md), with three findings that are not gains and four open
    items.
- Its release note says these things:
  - The new spec loader, the catalog, the generic detectors, the pipeline API and the hardware and
    EP API are in.
  - The old ONNX detectors, their `detector_type` keys and their `model_name` values go in a later
    release.
  - Intel Mac is not supported. `onnxruntime` is a base dependency. A GPU EP installs with
    `skellytracker-eps install` as a CUDA 13 plugin pack. The old ONNX detectors run on the CPU only
    ([ADR-N6E8](../decisions/entries/N6E8-onnxruntime-1-30-on-each-os.md)).
  - freemocap must not move to 2.0.0 before it migrates.
  - The calibration detectors use OpenCV 5.0, which removed a bias of +0.5 px from the ChArUco
    corners. A calibration made with OpenCV 4.13 or earlier that optimises the principal point has
    `cx` and `cy` about 0.5 px too large. freemocap holds the principal point fixed: there the
    difference goes into the extrinsics, the focal length and the distortion
    ([ADR-8YXH](../decisions/entries/8YXH-aruco-marker-threshold-and-charuco-corner-position.md)).
- Gate: each part of the [checkpoint](#checkpoint) is done. An exporter environment pins the
  pre-release and runs one model and one pipeline. The full suite passes.

## Phase 2 — After the checkpoint

Agents build the exporters again against the exporter kit, and add their models and pipelines
through the model addition workflow. The stages below are the work of skellytracker in this phase.

The passive record of `certify()`, its shadow comparison and the calibration of its limit are also
work of this phase, not of 1.11 ([ADR-Q9R6](../decisions/entries/Q9R6-certify-rulings-of-2026-11-21.md) item 3;
[certification build list](../decisions/open-work.md#certification-build-list)).

### 2.1 Delete the old YOLOX and RTMW (was Da)

**Status: ON HOLD (2026-12-02).** The old `Tracker` and its detectors stay for A/B tests against the
pipeline API. No stage deletes them until the user says so ([ADR-6Z51](../decisions/entries/6Z51-working-branch-upstream-merge-and-old-tracker.md) item 3).

- It comes after the checkpoint ([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md) item 7). The pipeline API keeps a working YOLOX and
  YOLOX+RTMW pipeline at each step.
- Delete `object_detectors/yolox/` (with `prepare_yolox_onnx`, `_yolox_dynamic_batch.py` and
  `yolox_decode.py`) and `keypoint_detectors/rtmw/`, with the old wholebody shim in
  `keypoint_detectors/rtmpose/wholebody/`: the modules, the sidecars, the demos and the registry
  entries. Delete their tests and golden fixtures, and each `shared/` fragment that only they use.
  Check first which `shared/` fragments the new sidecars need. A new sidecar needs no canonical
  mapping file: the registry holds the mappings
  ([ADR-23F5](../decisions/entries/23F5-landmark-schema-registry.md)).
- Update the README, the examples and the demos.
- Gate: the full suite passes without the deleted tests. The old RTMPose tests and the MediaPipe
  tests pass with no change of expected values.

### 2.2 The RTMPose replacements (was N6)

**Status: NOT STARTED.**

- The replacements of RTMPose body, hand and face come from OpenMMLab-Exporter through the
  acceptance gate of 0.1, on the pre-release
  ([ADR-AMJ8](../decisions/entries/AMJ8-replace-package-onnx-detectors.md) item 7). They block
  v2.0.0. The `model_id` values are proposals. The exporter applies the `model_id` rules.

  | Proposed `model_id` | Replaces | Keypoints | Input | Sizes, minimum |
  |---|---|---|---|---|
  | `rtmpose-body17` | `rtmpose-body`: `rtmpose-s_256x192`, `rtmpose-m_256x192` | 17 (COCO) | 256×192 | `s`, `m` |
  | `rtmpose-hand21` | `rtmpose-hand`: one size | 21 | 256×256 | `m` |
  | `rtmpose-face106` | `rtmpose-face`: one size | 106 | 256×256 | `m` |

- Each model has the contract of the two stage 1.9 models: `schema_version: "2.0.0"`, `batching.batch: 3`
  with `batching.batch_conversion`, and an fp32 and an fp16 artifact for each size, with `filename`
  and `sha256`.
- Each model names a registered landmark schema. The exporter writes each new schema file, with its
  canonical mapping, in the `model` bundle: the 17-point COCO body, the 21-point RTMPose hand and
  `LaPa_106` (no mapping). The body and hand mappings come from
  `rtmpose_body17_to_canonical_mapping.yaml` and `rtmpose_hand_to_canonical_mapping.yaml`
  ([ADR-23F5](../decisions/entries/23F5-landmark-schema-registry.md) item 6).
- Register the MediaPipe schemas: body (33), hand (21) and the 478-point face, with a face name
  that is not `MediaPipe_FaceMesh` (the 468-point model). Take the body and hand mappings from
  `mediapipe_body_to_canonical_mapping.yaml` and `mediapipe_hand_to_canonical_mapping.yaml`. The
  face has none. Then give the schemas to the groups of `mediapipe_tasks`
  ([ADR-23F5](../decisions/entries/23F5-landmark-schema-registry.md) items 1 and 7;
  [ADR-4MP6](../decisions/entries/4MP6-pipeline-point-groups-and-canonical-form.md) item 2; the
  [pipeline open work](../../skellyspecs/tracker-pipelines/decisions/open-work.md)).
- The built-in pipeline `rtmpose-body-hands-face`
  ([ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 3). Before it
  ships, measure the body17 hand ROI rule (elbow to wrist) and the face ROI rule. No reference
  defines them. The measurement also decides whether `min_size_px` comes back.
- Gate: the model gate of 0.1, run locally. `rtmpose-body-hands-face` runs.

### 2.3 Delete the old RTMPose, the old loader and the old processing (was Db)

**Status: ON HOLD (2026-12-02).** The old `Tracker` and its detectors stay for A/B tests against the
pipeline API. No stage deletes them until the user says so ([ADR-6Z51](../decisions/entries/6Z51-working-branch-upstream-merge-and-old-tracker.md) item 3).

- Delete `keypoint_detectors/rtmpose/` (body, face, hand, `rtmpose_keypoint_detector.py`,
  `rtmpose_preprocessing.py` and `run_demo.py`), with its sidecars, demos, tests and golden
  fixtures.
- Delete the old loader `core/sidecar/`. Then move `core/model_spec/` to `core/sidecar/` with one
  `git mv` ([ADR-AMJ8](../decisions/entries/AMJ8-replace-package-onnx-detectors.md) item 8).
- Move `core/detectors/shared/` into `core/model_zoo/detectors/shared/` when a new sidecar `$ref`s
  it. Otherwise delete the old fragments.
- Delete the old processing modules (`image_preprocessing.py`, `affine_crop.py`,
  `object_detection_decode.py` and `simcc_decode.py`), `golden_parity.py`,
  `test_image_preprocessing.py`, `test_object_detection_decode.py`, the old entries of
  `PACKAGE_RUNNERS` and the old `resolve_overlay_groups`.
- Delete `REMOVED_VALUES` and `MERGED_IMAGENET_MODES` in `skellytracker/tests/spec/test_package_traceability.py` when the
  model at `core/sidecar/` has none of those values.
- Gate: the full suite and the vector tests pass.
- After this stage, do the item "Code citations of `sidecar-spec.md`" below. The new code cites
  section IDs.
- **Code citations of `sidecar-spec.md`.** This item carries out item 3 of
  [ADR-CN15](../decisions/entries/CN15-spec-readme-is-the-only-entry-point.md). The docstrings and
  comments of the old package cite headings of `specs/model-sidecar/sidecar-spec.md`. Stage 2.3 deletes those modules. The new code cites the
  section ID of each section file, for example `pre.normalize`. A citation of the whole spec cites `specs/model-sidecar/README.md`. In `skellytracker/tests/spec/test_package_traceability.py`, change `CITATION`
  and `citations()` to read the section-ID form, so that `test_the_code_cites_the_spec` counts the
  new citations. Replace `test_every_spec_citation_in_the_code_names_a_heading_of_the_index` with a
  test that checks that each cited section ID exists (`section_ids()`). Remove `INDEX_PATH`,
  `normalized_heading` and `test_a_citation_compares_without_case_and_backticks`.
  `defined_keys()` in `tools/tests/test_examples.py` also reads `sidecar-spec.md`. Today only that
  file defines the top-level key `batching`. First give the top-level keys another source, for
  example a `batching` heading or Field row in `common/batching.md`. Then remove that path from its
  list. Change the citation check in
  [Checks](../../skellyspecs/.claude/skills/change-sidecar-spec/SKILL.md#checks) of the `change-sidecar-spec`
  skill, and remove the rule for the frozen file from its
  [Spec structure](../../skellyspecs/.claude/skills/change-sidecar-spec/spec-edit-rules.md#spec-structure). Each changed
  rule cites
  [ADR-CN15](../decisions/entries/CN15-spec-readme-is-the-only-entry-point.md).
  The user first changes the two links to the file in
  `specs/draft/exporter-guide/sidecars/README.md`
  ([ADR-x64y](../decisions/entries/x64y-draft-exporter-guide-folder.md)). Then delete
  `sidecar-spec.md`. Each link to it goes to `specs/model-sidecar/README.md` or to a section file. A
  decided entry gets its link repairs and a link-repair `_Edited` line. A plain-text path in a
  decided entry stays, because it is history.
  One more change goes with the deletion: the "Single source of truth" bullet of
  `specs/model-sidecar/README.md` names the section files, not "this document".
  After the deletion, a new root entry states that a plain-text path `specs/sidecar-spec.md` or
  `specs/model-sidecar/sidecar-spec.md` in a decided entry means `specs/model-sidecar/README.md`
  ([ADR-CN15](../decisions/entries/CN15-spec-readme-is-the-only-entry-point.md)).

### 2.4 Delete the old run code (was Dc)

**Status: ON HOLD (2026-12-02).** The old `Tracker` and its detectors stay for A/B tests against the
pipeline API. No stage deletes them until the user says so ([ADR-6Z51](../decisions/entries/6Z51-working-branch-upstream-merge-and-old-tracker.md) item 3).

- It comes after 2.3, when each built-in runs as a pipeline config. Delete `core/tracker/`
  (`Tracker`, `DetectionStage`, `MultiPersonTracker`), the old `core/sessions/` code
  ([ADR-D8DH](../decisions/entries/D8DH-sessions-errors-and-the-ready-rule.md) item 13), `TrackerConfig`, `DetectionStageConfig`, the
  old detector contract and each old config base, `object_detectors/keypoint_bbox/`,
  `precomputed_object_detector.py`, the three old MediaPipe detector classes and `run_demo.py`, the
  old annotators, the demo builders, and the two MediaPipe canonical mapping files, after stage 2.2
  moved their mappings to the registry
  ([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md) item 7;
  [ADR-0XW9](../decisions/entries/0XW9-entry-points-layout-guard-test-and-session-code.md) item 5;
  [ADR-23F5](../decisions/entries/23F5-landmark-schema-registry.md) item 7).
- Also delete `core/tracker/task_events.py`, the `event_collector` argument of `Tracker.process_batch`
  and the `cuda` bridge of the old session code
  ([ADR-92BE](../decisions/entries/92BE-legacy-path-for-the-freemocap-metrics-stage.md)).
- Also delete `describe_port` of `core/pipelines/loading.py`, its export and its test: only the
  legacy path of the freemocap metrics stage calls it
  ([ADR-C3A4](../decisions/entries/C3A4-describe-port-for-the-legacy-path.md)).
- charuco and aruco become plain classes with their own frozen config dataclass and `detect(image)`.
  They subclass no base
  ([ADR-0XW9](../decisions/entries/0XW9-entry-points-layout-guard-test-and-session-code.md) item 4). The
  calibration demos call these classes. The public factory `create_detector` keeps its signature
  and its options, and the result keeps `detect(image)` and `close()`. This stage defines the
  result type of `detect` of the plain classes. `core/detectors/calibration.py` keeps its names,
  and `CharucoBoardDefinition` stays a Pydantic model that is not frozen
  ([ADR-KE1C](../decisions/entries/KE1C-one-public-detector-factory.md)).
- Move the tests that still apply to the new runtime. The cases of `test_keypoint_bbox_detector.py`
  and `test_detection_stage_hierarchy.py` seed `boxes_from_points` vector cases only when their meaning
  is the same ([ADR-3SF2](../decisions/entries/3SF2-pipeline-spec-and-node-workflow.md) item 4). The
  minimum-size case does not move.
- Gate: the full suite passes. Each built-in runs as a pipeline config. The MediaPipe built-in gives
  the expected point sets (body, both hands, face). It has no keypoint parity with the old builders,
  because Holistic is a different graph.

### 2.5 Release 2.0.0

**Status: NOT STARTED.** Stages 2.1, 2.3 and 2.4 are on hold, so the content of this release is open:
the user decides if 2.0.0 ships with the old code ([ADR-6Z51](../decisions/entries/6Z51-working-branch-upstream-merge-and-old-tracker.md) item 3).

- The 2.0.0 release comes after 2.4. 2.0.0 ships with the old detectors and the old run code
  already deleted. Thus freemocap migrates one time ([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md) item 7).
- Its release note warns that these are gone: the old ONNX detectors, their `detector_type` keys and
  `model_name` values, `canonical_mapping_path()`, `Tracker`, `TrackerConfig`,
  `DetectionStageConfig` and the old MediaPipe detector classes. freemocap uses them, so it must not
  move to 2.0.0 before it migrates.
- **Ruff rule review.** Examine the rules that ruff 0.16 added to the default set, and ISC004.
  Decide which rules to adopt, and fix their findings
  ([ADR-D3VP](../decisions/entries/D3VP-ruff-0-17-with-the-old-rule-set.md) item 3).
- **Test coverage review.** Review the test coverage of the package code. Add the tests that the
  review finds missing.
- **Certify model files.** Before this release, move the model files of the certify suite from the
  personal Hugging Face account to an account of the freemocap organisation. Change the addresses
  of the list `models` of `ep_catalog.yaml`. The SHA-256 values do not change
  ([ADR-XM9C](../decisions/entries/XM9C-rulings-of-2026-11-23-on-ci-models-frames-and-upstream-reports.md) item 3).
- Gate: the full suite passes. The ruff rule review and the test coverage review are done.
- **The first package release.** Added on 2026-11-03. The spec version is the skellytracker
  version. The spec has no `vNEXT`, and the open target is `2.0.0`
  ([ADR-6GE2](../decisions/entries/6GE2-spec-version-follows-skellytracker.md)). Thus 2.5 is
  the first package release that ships the spec: the skellytracker `2.0.0` release, after stage 2.4. It is the first
  release that loads `"2.0.0"`, thus the new loader of stage 1.4 comes before it (the item SemVer `schema_version` of 1.4). The parts of the former M7, M8, M9 and M11 that apply before `vNEXT` are moot. In the other text of this plan, `vNEXT` means the open target `2.0.0`.

### 2.6 EP install from one source, and the offline installers

**Status: IN PROGRESS.** Steps 1 to 5, step 7 and step 11 are done. The watch of step 11 starts when
its workflow is on the default branch of the upstream repository: not verified. Step 2 removed the ROCm 10.0 and 10.1 packs
of step 4: one lock holds one version of a package. Step 5 has the folders `eps/` and `models/`: the
lookup of an ONNX file and of a task file of MediaPipe in `models/` is done. The rest of step 6 is open. The gate of step 5 passed on 2026-12-07 on Windows 11 with one RTX 3070:
`certify("full")` on `trt-rtx` and `cuda` gave 88 `pass`, 18 `record-only` and no `fail`, with the three
packs only in a read-only bundled folder and an empty EP store. Linux is not verified. The decisions:
[ADR-J6N5](../decisions/entries/J6N5-ep-wheel-versions-in-pyproject.md),
[ADR-S4T7](../decisions/entries/S4T7-minimal-and-offline-installers.md),
[ADR-X08T](../decisions/entries/X08T-amd-eps-rocm-wheels-and-field-test-offer.md),
[ADR-1T7J](../decisions/entries/1T7J-additional-permission-for-nvidia-libraries.md) and
[ADR-T0C1](../decisions/entries/T0C1-model-sources-and-user-sources.md).

1. The `ep-` dependency groups, the indexes and the override in `pyproject.toml`. `uv lock`.
2. `tools/ep_catalog.py --refresh` from `uv.lock`. The catalog loader fills the versions from
   `ep_lock.yaml`. Gate: each pack row whose wheels do not change is the same as before.
3. The guards: the comment, the pre-commit hook, the skill `change-ep-versions` and the rule in
   `AGENTS.md`. The test of the metadata of a built wheel.
4. Remove the ROCm 10.0 and 10.1 packs and the Windows ML `migraphx`. `install amdgpu` and
   `remove amdgpu` take the key with no `--windows-ml` flag.
5. The second place: the call of an application for `eps/` and `models/`, the pack state and
   `PackStatus`. Gate: the GPU tests pass, and `certify` passes on `trt-rtx` and on `cuda` from a
   read-only folder.
6. The model sources of [ADR-T0C1](../decisions/entries/T0C1-model-sources-and-user-sources.md).
   Its parts, in order:
   - `models/` in the lookup of an ONNX file and of a task file of MediaPipe. Done.
   - A node with `sidecar_sha256` uses the sidecar with that hash, in each version and each channel.
     Done: the rule is in [Selection](../../skellyspecs/model-sidecars/format/file-layout.md#selection)
     step 1, and `_select` of `core/detectors/catalog.py` applies it.
   - `model_sources.yaml` with the two repositories and the pinned commit of `prod`. Done.
   - The sources of the user, and `source` and `channel` in each catalog entry. Done.
   - A key with no version gives the newest version of the channels `builtin` and `prod` only. A
     sidecar or a pipeline file of the channel `experimental` or `user` needs a pin or a hash. Done:
     Selection steps 2 and 3, in the two catalogs.
   - The refresh of a list from the file-list API, with the state "not fetched". Done: one live
     refresh of the empty repository `prod` passed on 2026-12-08. A refresh of a repository with files
     is not verified.
   - The download plan and the download of the ONNX files of a model or of a pipeline, with progress
     and cancel: `plan_model_download`, `plan_pipeline_download` and `download_models`. A refresh gets
     each sidecar and each pipeline file. Done on fake responses. One download of the files of the two
     built-in ONNX pipelines from `prod` passed on 2026-12-08
     ([ADR-BSP7](../decisions/entries/BSP7-certify-and-download-with-rtmw-l-256.md) item 4). The plan of a pipeline selects the sidecar of each node as the run does.
   - The re-exported `yolox-person` and `rtmw-wholebody133` (bundle versions 6 and 8, size `m` only)
     are in the package and in `prod` from 2026-12-08. `model_sources.yaml` pins the commit of `prod`,
     and `certification.models` of the EP catalog names the four files at that commit. Done.
   - The default pipeline `yolox-rtmw-wholebody` moves to the RTMW model `rtmw-x-l_256x192`, the
     default of freemocap before, and a new "High Res" pipeline uses `rtmw-x-l_384x288` (the user,
     2026-12-08). Done: bundle version 9 of `rtmw-wholebody133` (`source.version` 1.1.0) adds the
     sizes `l-256` and `l-384` to the size `m`. The package holds its sidecar and its parity files.
     `yolox-rtmw-wholebody` uses the size `l-256`, and the new built-in pipeline
     `yolox-rtmw-wholebody-high-res` is the same graph with the size `l-384`. The four new ONNX
     files are in `prod`, `model_sources.yaml` pins the new commit of `prod`, and
     `certification.models` names the eight files of the two package sidecars at that commit. Both
     pipelines run one image on the CPU EP with the real models, and both run a video on `cuda` and
     `trt-rtx` on one RTX 3070 (the local GPU gate). The checks of `certify()` keep the default
     pipeline, thus the size `l-256` (the user, 2026-12-08). The reviewed rows of `ep_evidence.yaml`
     stay valid: a row is for the EP version set on a GPU, not for a model (the user, 2026-12-08).
     `certify("full")` passes on that system with the size `l-256`, and `certification.seconds` and
     `certification.thresholds` do not change: the check `video` took at most 11.0 s on `trt-rtx`
     and 4.6 s on `cuda`, and `certify("quick")` took at most 30.7 s
     ([ADR-BSP7](../decisions/entries/BSP7-certify-and-download-with-rtmw-l-256.md)).
     `skellytracker/tests/certify_suite/certify_eps.py` fetches only the model files of the
     certify pipeline. An offline installer holds the RTMW files of the two pipelines, and the size
     `m` stays in the sidecar and in `prod` (the user, 2026-12-08). The package-side parity gate on
     the reference files is still open.
   - The four model files of the export before are removed from the head of the repository
     `skellytracker-certify-models` (the user, 2026-12-08). An address that pins its older commit still
     gives them. That repository stays for the test data and the test images. Done.
7. The value of `recommend()` for the field-test EP of a GPU.
8. The command that fills a folder for one installer kind. Done: `skellytracker-eps bundle KEY... --out FOLDER`
   writes `FOLDER/eps` with the packs of the EP keys and `FOLDER/models` with the model files of the
   built-in pipelines, for the OS of the build. `--no-models` writes no `models`. A run with the
   real packs and a real download is not verified: the tests use fake wheels and files of this
   system.
9. The ROCm wheels in the pack `migraphx`, and the choice of the device wheel. Done in the code, and
   not verified on an AMD system:
   - The group `ep-migraphx` holds `rocm-sdk-core`, `rocm-sdk-libraries` and 15 device wheels of ROCm
     10.2.0, from the index `amd-rocm`. The 17 wheels resolve in one group (`uv lock`).
   - The reader of the ROCm target of an AMD GPU on Linux (`GpuInfo.amd_gfx_target`, from the KFD
     topology). `plan_install()` takes the two base wheels and the device wheel of each GPU of the
     host. `skellytracker-eps bundle` takes each device wheel. A GPU with no device wheel is
     `unsupported`. The host needs no ROCm.
   - No install writes the debugger ROCgdb or the trace decoder of the profiler (`unpack_excludes`
     of the pack row).
   - The certify facts: the reason codes `gfx-target-unknown` and `gfx-target-unsupported`, the
     checks `<ep>:probe`, `<ep>:video` and `<ep>:live` of `migraphx`, and
     `details.eps.<label>.amd_gfx_target`. A certify report from a Linux system with an AMD GPU
     verifies the reader, the load of the ROCm libraries from the pack folder, and the run with no
     debugger and no trace decoder ([hardware-runs.md](../decisions/hardware-runs.md)).
10. The two DirectML checks. The PyInstaller test asserts that a frozen application on Windows holds
    `DirectML.dll`. Done. The certify report records the version and the place of the `DirectML.dll` that the child of
    `<ep>:video` loaded, in `details.eps.<label>.directml_library` (the user, 2026-12-08). Done. The
    text of section 3.6 of the report format of skellycertify is with the skellycertify session.
11. The weekly watch for the Windows wheel of AMD.
12. The docs site and `AGENTS.md`. Done: the pages give the download plan of the model files, the channels,
    the pin of a file of a user root, and the pack `migraphx` that holds ROCm. The download call of the
    example of the installation page is not run.

Later work, not a step of this stage: an update of an installed application to newer models of `prod`,
with no new release of the package (the user, 2026-12-08).

Later work, not a step of this stage: the skill `change-ep-versions` grows into a general skill. It
then checks that a version of an EP or of ONNX Runtime works on each platform before a change.

The installers, the prompt and the download page are work of freemocap.

### freemocap migration

freemocap is outside this plan. It uses the old detectors and their keys, so it must not move to
2.0.0 before it migrates ([ADR-AMJ8](../decisions/entries/AMJ8-replace-package-onnx-detectors.md)).
freemocap moves to `pipelines` itself. skellytracker gives no adapter to the old `Observation`
([ADR-ZYS9](../decisions/entries/ZYS9-pipeline-outputs-running-sharing-inside-one-run.md) item 1). The migration has
these parts:

- **Point names.** A pipeline point name is `<group>/<point>`, for example
  `left_hand/left_thumb1`. The outputs `wholebody` and `holistic` deliver the canonical names, which
  carry the side in the region, for example `left_hand/wrist`, and the output schema gives them as
  `point_names` (stage 1.10;
  [ADR-4MP6](../decisions/entries/4MP6-pipeline-point-groups-and-canonical-form.md);
  [ADR-9HTX](../decisions/entries/9HTX-pipeline-node-and-port-redesign.md) item 14). freemocap
  needs no map of its own and does not call `to_canonical`.
- **Frame index.** The outputs, the timing events and the taps use `frame_index`, not
  `frame_number`.
- **Charuco.** charuco runs through `detectors`, beside the pipeline, on the same frames. Pipelines
  have no calibration node
  ([ADR-0XW9](../decisions/entries/0XW9-entry-points-layout-guard-test-and-session-code.md) item 4). Remove the
  link between charuco and the tracker in the typed recording graph. freemocap makes the detector
  with `create_detector("charuco@skellytracker", board=...)` of `skellytracker.core.detectors`,
  and it imports the board model `CharucoBoardDefinition` and each calibration helper from
  `skellytracker.core.detectors.calibration`. It imports no module of `calibration_detectors`, no
  detector class and no config class of a detector. The `TrackerMapping` of this package does not
  read `CHARUCO_BOARD_MAPPING`: `from_yaml` has no `known_tracker_keypoints` argument, and it
  does not know the key `passthrough_keypoints_as_landmarks`. The port did not take that
  `TrackerMapping` change of `sfn26`. The user decides how freemocap reads the mapping ([ADR-KE1C](../decisions/entries/KE1C-one-public-detector-factory.md)).
- **Resets.** Remove `max_consecutive_misses=10`. `smooth_keypoints` has only `reset_after_ms`, and
  `mediapipe_tasks` has no reset
  ([ADR-6JWJ](../../skellyspecs/tracker-pipelines/decisions/entries/6JWJ-mediapipe-video-landmarker-does-not-stick.md)).
- **Timestamps.** A `live` caller must give a `timestamp_ms` that increases. A `live` run has no
  fallback.
- **Frame rate.** The hard-coded 30 fps goes. A `video` caller gives `timestamp_ms` or the run
  parameter `fps`.
- **Dependency pins.** freemocap pins `mediapipe==0.10.33` in a uv override. It uses the exact pins
  of skellytracker ([ADR-N6E8](../decisions/entries/N6E8-onnxruntime-1-30-on-each-os.md)). freemocap gets the GPU EPs from the plugin packs of `eps`, not
  from ONNX Runtime extras. The user changes freemocap.

### Later

- The docs site. `skellytracker-docs/` came from the branch `sfn26` (commit `2d356a6c`). Its pages
  are rewritten for `detectors`, `pipelines`, `eps` and `certify()`. `npm ci` and `npm run build`
  in that folder build the site, and a broken link fails the build. No person reviewed the pages.
  The workflow `deploy-docs.yml` of `sfn26` is not here: the user decides when it lands and when
  GitHub Pages goes on. A change of the public API must change its page in the same commit.
- Move the ONNX files of `core/model_zoo/` to a Hugging Face repo
  ([ADR-AMJ8](../decisions/entries/AMJ8-replace-package-onnx-detectors.md) item 5).
- Multi-person tracking with the new pipelines: an `associate` node gives the rows an identity
  across frames, and removes the limit of `V-pipeline.graph-11`. Until then, each `track_ids` value
  is -1, and v2.0.0 tracks one person.
- A better batch strategy than the padding of missed frames and crops, for example no work for a
  padded frame.
- The `boxes` input of `mediapipe_tasks`, with `min_size_px` on `boxes_from_points` and
  `assumed_handedness` on the `hand` variant. Do it when MediaPipe on a YOLOX box or the cropped
  MediaPipe tracker of freemocap needs it.
- The decomposed ONNX Holistic. It waits for sidecar proposals: a crop that takes a rotated ROI,
  weighted NMS, detection keypoints and the `roi_refiner` role
  ([ADR-7NY2](../decisions/entries/7NY2-pipeline-form-graph-and-nodes.md) item 7).
- Real tiny models in CI, from the Hugging Face repo, with a trimmed upstream reference. CI uses
  generated models until then ([ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md)).
- Face blendshapes. This is planned work after the merge with the freemocap development-streaming
  work. The `mediapipe_tasks` node of v2 gives no blendshapes.
- **GitHub Issues.** After the Issues channel exists, the text goes in an issue and the patch in a
  fork PR. Before the first fork PR, harden CI: `pull_request` and not `pull_request_target`, a
  read-only `GITHUB_TOKEN`, an approval before a workflow of an outside contributor runs,
  CODEOWNERS for `.github/` and `tools/`, and branch protection on `development`.

#### Later item A — Hands with no body model, for an unknown number of people

The user asked for this item on 2026-11-20. It is in the package from 2026-12-02, in the spec
version 2.0.0
([ADR-A562](../../skellyspecs/tracker-pipelines/decisions/entries/A562-hand-side-associate-hands-output.md)).

**What exists.**

- The built-in pipeline `mediapipe-hands-tasks`: one MediaPipe Hand Landmarker on the full frame of
  each camera, for up to 4 hands, then the node `associate`. It uses no body model.
- A `keypoints` row has the field `side`. The `hand` variant of `mediapipe_tasks` sets it
  ([Node: MediaPipe Tasks](../../skellyspecs/tracker-pipelines/nodes/mediapipe_tasks.md#behaviour)).
- The node type `associate` gives each row a track id for each camera, and it votes the side
  ([Node: associate](../../skellyspecs/tracker-pipelines/nodes/associate.md#behaviour)). Its input can
  have more than one row. `V-pipeline.graph-11` stays for the smoothers, `redetect_trigger` and each
  `@prev` input.
- The output key `hands` delivers `HandKeypoints`: the canonical form, with `side` and `track_ids`
  ([Outputs](../../skellyspecs/tracker-pipelines/outputs.md#fields)).

**What is open.**

- The freemocap side: freemocap needs a mapping from hand rows to people and sides. The user
  changes freemocap.
- `associate` has the defaults of the old hand tracker. On the public sample recording, one person
  got 28 to 39 tracks for each camera in 222 frames
  ([ADR-SP5Q](../decisions/entries/SP5Q-hand-tracks-of-associate-on-the-sample-recording.md)): the match cost of a hand that comes back after
  some missed frames is above `max_match_cost`. `keypoint_distance_px` is a pixel value, so the
  default depends on the image size. A distance relative to the hand box needs a new proposal and a
  recording with known hand identity.
- An ONNX route for the hand models, for a GPU. The research note
  [`research/gpu-hands-feasibility.md`](../research/gpu-hands-feasibility.md) gives what is known.

#### Later item B — An RTMW body with MediaPipe hands on crops

The user asked for this item on 2026-11-20: an RTMW body with MediaPipe hands cropped at the
wrists. It is not started. It is not a part of 2.0.0.

**Goal.** One pipeline gives the body, the feet and the face of RTMW and the hands of MediaPipe.
MediaPipe runs on one crop for each hand.

**What `sfn26` did.** The file `TRACKER_COMPOSITION.md` of the branch `sfn26` (commit `2d356a6c`)
describes a preset with this composition.

- Its first crop used the wrist and the forearm. Its later crop uses the fingertips: the centre is
  the mean of the index tip and the pinky tip. For the side, the file gives 3 times the larger
  distance from the wrist to a tip, with a minimum of 30 pixels, in one place, and "4x size" in a
  table. That table gives the count of finite hand keypoints in an excerpt of 36 observations: 714
  with the wrist crop and 840 with the fingertip crop on one recording, and 987 and 1323 on the
  other.
- Each cropped MediaPipe detector asks for one hand, with a side that the caller gives.
- A hand that is not found gives NaN coordinates. The preset never puts the RTMW hand in its place.
- The file reports one comparison of two presets on two recordings: 14.19 ms against 55.37 ms for
  each tracking call, and 95.45 % against 21.70 % of the hand keypoints available. The file says
  that these counts are not accuracy measurements. This repository did not repeat the comparison.

**What stops it today.**

- The `mediapipe_tasks` node has no `boxes` input
  ([`mediapipe_tasks`](../../skellyspecs/tracker-pipelines/nodes/mediapipe_tasks.md#behaviour);
  [ADR-V7GZ](../decisions/entries/V7GZ-pipeline-api-device-and-vram-reserve.md) item 4). The list
  above has this open work, with `min_size_px` on `boxes_from_points` and `assumed_handedness`.
- The other path is an ONNX hand model, which is the decomposed ONNX Holistic of the list above.
- The output `holistic` needs the groups `body`, `right_hand`, `left_hand` and `face` from one
  port ([Outputs](../../skellyspecs/tracker-pipelines/outputs.md#fields)). A port that mixes RTMW groups and MediaPipe groups
  needs a rule for the point names and the landmark schemas of each group.

**Steps.**

1. Repeat the comparison of `sfn26` on the sample recording with the pipelines of this package:
   hand keypoints available, and the time for each frame. Do this before each other step. The
   result decides if the item continues.
2. Write the node proposal for the `boxes` input of `mediapipe_tasks`, with `min_size_px` and
   `assumed_handedness`. Decide the crop rule in the proposal: wrist, or fingertips as `sfn26`.
3. Write the proposal for an output that holds groups of two models.
4. Implement the nodes, add the pipeline example and its vectors.
5. The freemocap side: the mapping must take the hand points with the MediaPipe names and the body
   points with the RTMW names. `tracker_profiles.py` of `sfn26` held this choice. The user changes
   freemocap.

#### Later item C — DeepLabCut models through the intake, with a new repository `DeepLabCut-Exporter`

The user decided on 2026-11-20: `tools/dlc_inference/` and `tools/dlc_training/` of `sfn26` go to a
new repository `DeepLabCut-Exporter`. The model then goes through the usual sidecar and pipeline intake.
It is not started. It is not a part of 2.0.0.

**What `sfn26` has.** `tools/dlc_training/` is the offline training environment of a DLC experiment,
with a synthetic dataset and an inference contract (`INFERENCE_CONTRACT.md`). `tools/dlc_inference/` exports the model to ONNX and
checks parity. Its `README.md` says that the supported contract is CUDA FP32 with `use_tf32=0`, and
that a run with TF32 failed the confidence tolerance.

**Gaps in the specs, to check at the intake.**

- A `keypoint_coordinates` point with finite coordinates has the score 1.0
  ([changelog](../../skellyspecs/model-sidecars/changelog.md), row 46). A DLC model gives a confidence for each point.
- The sidecar has no field that tells a host to turn TF32 off.
- The model reads the whole image and gives one instance. Find if a keypoint detector role with no
  box input describes it.
- The `outputs` block has no key for points that are not a human body.

**Steps.**

1. The user makes the repository `DeepLabCut-Exporter`. The two tool folders move there from `sfn26`. This
   repository gets no copy.
2. The exporter fills in the model intake with the skill
   [`author-sidecar`](../../skellyspecs/.claude/skills/author-sidecar/SKILL.md). Each gap above becomes a
   `near-miss` or a `gap` of the intake, and then a proposal
   ([`propose-sidecar-change`](../../skellyspecs/.claude/skills/propose-sidecar-change/SKILL.md)).
3. The user decides each proposal. The accepted ones land with the skill
   [`change-sidecar-spec`](../../skellyspecs/.claude/skills/change-sidecar-spec/SKILL.md).
4. A pipeline bundle for the model follows, with the skill
   [`change-pipeline-spec`](../../skellyspecs/.claude/skills/change-pipeline-spec/SKILL.md).
5. The freemocap side: a DLC model has its own point names. freemocap needs a mapping file for
   them. The user changes freemocap.

## Verification

- `uv run pytest -m "not video"` passes. On Windows with Python 3.11 or 3.12, run the MediaPipe
  tests apart ([`skellytracker/AGENTS.md`](../skellytracker/AGENTS.md#tests)).
- The MediaPipe tests pass with no change of their expected values, except in the one commit of the
  MediaPipe change and in 2.4.
- The vector cases of each new `PACKAGE_RUNNERS` entry agree (`uv run pytest tools/tests`).
- The detector and pipeline tests on generated ONNX models pass on the three operating systems.
- The exporter parity tests pass locally: the acceptance gate of 0.1 for each new model, against the
  upstream reference output of the exporter.
- `uv run ruff check skellytracker/ tools/` passes. Do not run `black` or `isort` on the package.
- After 1.10, run `python -m skellytracker --pipeline <key>` against a webcam or a test video, and
  look at the drawn outputs.

## Resuming this plan in a fresh session

Phase 0 and the stages 1.1 to 1.10 are done. The open stages are 1.11, 2.2, 2.5
and 2.6, and stages 2.1, 2.3 and 2.4 are on hold ([Stage order](#stage-order)). The Open items of
each done stage stay under its heading. Before you start, read [ADR-NHM3](../decisions/entries/NHM3-phases-to-the-exporter-checkpoint.md), [ADR-N6E8](../decisions/entries/N6E8-onnxruntime-1-30-on-each-os.md), [ADR-AMJ8](../decisions/entries/AMJ8-replace-package-onnx-detectors.md) and [ADR-0XW9](../decisions/entries/0XW9-entry-points-layout-guard-test-and-session-code.md). For pipeline work, read the [pipeline spec](../../skellyspecs/tracker-pipelines/README.md) and its [decision log](../../skellyspecs/tracker-pipelines/decisions/README.md). Use the skill `implement-sidecar-section` for each sidecar section, and the skill `implement-pipeline-node` for each node type.

## Reference examples

Moved to [Reference examples](../../skellyspecs/model-sidecars/model-addition-workflow/reference-examples.md) in the model addition workflow ([ADR-B9FM](../decisions/entries/b9fm-finished-sidecar-plans.md)). That file gives what the examples are and how to provide or replace an example.
