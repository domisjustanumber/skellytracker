# OpenTelemetry for the system and metrics records: research note

**Status:** open. Research note, 2026-12-02. Not a decision. The first research was on 2026-11-02.
This note checks it again against the code and the sources of 2026-12-02. A source can change after
that date.

Subject: must the records of `core.system` and `core.metrics`, and the timing events of a pipeline
run, use the OpenTelemetry (OTel) form?

Questions:

1. Which fields of the records have an OTel semantic convention, and with which stability?
2. What would OTel give this package and its consumers?
3. What would it cost?
4. What event or measurement must come before a build?

Marks used in this note:

- **Code:** the code of this repository says it on 2026-12-02. The note names the module.
- **Measured:** this project measured it. The note names the decision entry.
- **Documented:** a source says it. The note gives its citation marker.
- **Inferred:** the writer derived it from a documented fact or from the code. It is not a fact.
- **Not recorded:** a check of 2026-11-02 found it, but no decision entry records it. It is not a
  measured fact. A worker must measure it again before a decision.
- **Not found:** the pages that the writer read do not say it.

## 1. Status

- Nothing is built. The package has no OTel dependency. `uv.lock` and `pyproject.toml` hold no
  `opentelemetry` package (code).
- The result of the research is "do not build" (section 7). Plain frozen records stay the API.
- No decision entry refuses OTel. When a person decides, a decision entry records it, and the status
  line of this note cites that entry.

## 2. What the package has today

All statements of this section are **code**.

**Records of `core.system`** ([`records.py`](../skellytracker/core/system/records.py)). 15 frozen
dataclasses with 89 fields in total. Each value is fixed while the application runs. The groups:
the host (`HostInfo`, `GpuInfo`, `NvidiaGpuInfo`, `VirtualizationInfo`, `ContainerInfo`,
`NvidiaContainerInfo`), the runtime (`RuntimeInfo`, `NvidiaRuntimeInfo`), the environment
(`EnvironmentInfo`, `PythonInfo`, `PackageInfo`, `PackageSource`) and the loaded libraries
(`LoadedLibrariesInfo`, `NvidiaLoadedLibrariesInfo`, `LibraryVersion`). `RuntimeInfo` gives the ONNX
Runtime facts and `ep_names`. The status of each EP is not in `core.system`: `core.eps` gives it
(`EpStatus`, `PackStatus` in [`core/eps/records.py`](../skellytracker/core/eps/records.py)).

**Records of `core.metrics`** ([`records.py`](../skellytracker/core/metrics/records.py)). 4 frozen
dataclasses with 21 fields: `LiveSample`, `ProcessSample`, `GpuSample` and `GpuProcessSample`.
[`live.py`](../skellytracker/core/metrics/live.py) holds `LiveSampler` and `free_vram(device)`.
`LiveSampler.sample(pids)` takes one sample when the caller calls it. The caller sets the cadence.

**Units.** Memory is `int` bytes. Time is `int` ns from `time.perf_counter_ns()`. A field whose name
ends in `utilization` is a `float` ratio from 0 to 1. A CPU utilization is a share of all logical
CPUs ([package rules](../skellytracker/AGENTS.md#onnx-runtime)). A record has no `dict` field, so it
hashes, pickles and converts to JSON with `dataclasses.asdict`.

**Fields with no OTel counterpart in the first research.** `LiveSample.load_average_1m` and the
groups `VirtualizationInfo`, `ContainerInfo`, `EnvironmentInfo` and `LoadedLibrariesInfo` came after
it. `ProcessSample.vram_used_bytes` is the Windows PDH value, summed over all GPUs, and `None` off
Windows.

**Timing of a pipeline run** ([`timing.py`](../skellytracker/core/pipelines/timing.py)). An event is
a plain `dict` with the keys `images`, `node_id`, `span`, `batch_size`, `start_ns` and `end_ns`. A
timing file is JSONL: a header line, then one line for each event. The header has the key `anchor`
with `perf_counter_ns` and `unix_ns`, read at the same time. `task_ids(event)` gives
`{frame_index}:{camera_id}:{node_id}:{span}` for each image of an event.

**Timing of the old tracker** ([`task_events.py`](../skellytracker/core/tracker/task_events.py)).
`TrackerTaskEvent` has `task_id`, `parent_task_ids`, `stage`, `camera_id`, `frame_number`,
`start_time_ns` and `end_time_ns`. Only the legacy path of the freemocap metrics stage uses it.
It stays with the old tracker, which the project keeps for A/B tests
([ADR-6Z51](../decisions/entries/6Z51-working-branch-upstream-merge-and-old-tracker.md) item 3).

## 3. What the decisions already settle

This note does not decide these points again.

- `system/`, `metrics/` and `eps/` are under `core/`
  ([ADR-0XW9](../decisions/entries/0XW9-entry-points-layout-guard-test-and-session-code.md) item 3).
- `core/metrics/` holds only system-level live values. The pipeline timing and its aggregation are in
  `core/pipelines/timing.py`. The pipeline spec defines the timing events
  ([ADR-J4SH](../decisions/entries/J4SH-pipeline-api-second-consolidation.md) item 4).
- The fields of `probe_host()`, `free_vram(device)` and the device key of a GPU
  ([ADR-P1F3](../decisions/entries/P1F3-hardware-probe-devices-and-multi-gpu.md) items 2, 3 and 5).
- An application takes each host fact from `core.system` and `core.metrics`. This package sends no
  ping ([ADR-K8Q0](../decisions/entries/K8Q0-platform-rulings-of-2026-11-19.md) item 1).
- ONNX Runtime telemetry is off by default
  ([ADR-BZ7X](../decisions/entries/BZ7X-onnx-runtime-telemetry-switch-and-scan.md)). That is a
  different subject: it is the telemetry of a dependency, not an export of the records.
- No tracked text holds a host name, a user name or an absolute path in a user folder
  ([ADR-0030](../decisions/entries/0030-no-private-data.md)).

## 4. What OpenTelemetry documents

### 4.1 The fields that have a convention

Each row is **documented** by the page in the last column. "Dev" is Development. "RC" is Release
Candidate. No row is Stable.

| Field | OTel name | Kind, unit | Status | Source |
|---|---|---|---|---|
| `HostInfo.os_name` | `os.type` | resource attribute; lower-case values, for example `windows`, `linux`, `darwin` | Dev, Required | [@otelSemconvOs] |
| `HostInfo.os_release`, `HostInfo.os_version` | `os.version` | resource attribute | Dev | [@otelSemconvOs] |
| `HostInfo.arch` | `host.arch` | resource attribute; values `amd64`, `arm64` and others | Dev | [@otelSemconvHost] |
| `HostInfo.cpu_name` | `host.cpu.model.name` | resource attribute of the opt-in entity `host.cpu` | Dev | [@otelSemconvHost] |
| `HostInfo.cpu_logical_cores`, `HostInfo.cpu_physical_cores` | `system.cpu.logical.count`, `system.cpu.physical.count` | UpDownCounter, `{cpu}` | Dev | [@otelSemconvSystemMetrics] |
| `HostInfo.memory_total_bytes` | `system.memory.limit` | UpDownCounter, `By`, opt-in | Dev | [@otelSemconvSystemMetrics] |
| `LiveSample.cpu_utilization` | `system.cpu.utilization` | Gauge, `1`, opt-in | Dev | [@otelSemconvSystemMetrics] |
| `LiveSample.memory_used_bytes` | `system.memory.usage` with `system.memory.state` = `used` | UpDownCounter, `By` | metric Dev; value `used` RC | [@otelSemconvSystemMetrics] |
| `LiveSample.memory_available_bytes` | `system.memory.usage` with `system.memory.state` = `available` | UpDownCounter, `By` | Dev | [@otelSemconvSystemMetrics] |
| `ProcessSample.cpu_utilization` | `process.cpu.utilization` | Gauge, `1`, opt-in; the attribute `cpu.mode` is Required | RC | [@otelSemconvProcessMetrics] |
| `ProcessSample.rss_bytes` | `process.memory.usage` | UpDownCounter, `By` | RC | [@otelSemconvProcessMetrics] |
| `GpuInfo.vram_total_bytes` | `hw.gpu.memory.limit` | UpDownCounter, `By` | Dev | [@otelSemconvGpu] |
| `GpuSample.utilization` | `hw.gpu.utilization` | Gauge, `1` | Dev | [@otelSemconvGpu] |
| `GpuSample.vram_used_bytes` | `hw.gpu.memory.usage` | UpDownCounter, `By` | Dev | [@otelSemconvGpu] |
| `GpuInfo.key`, `GpuSample.key` | `hw.id`: "unique within the monitored host" | attribute, Required on each GPU metric | Dev | [@otelSemconvGpu] |

### 4.2 The fields with no convention

- **Documented.** The GPU page has no per-process metric [@otelSemconvGpu]. So
  `ProcessSample.vram_used_bytes` and `GpuProcessSample` have no convention.
- **Documented.** The system metrics page has no load average metric. It gives
  `system.linux.cpu.load_1m` only as an example of an OS-specific name [@otelSemconvSystemMetrics].
- **Not found.** A convention for the ONNX Runtime packages, the EP names, the CUDA facts, the
  Python packages and the loaded libraries. The writer read only the pages of the sources list.
- **Not checked.** The OTel container and virtualization conventions against `ContainerInfo` and
  `VirtualizationInfo`. The other `hw.*` attributes (vendor, model, driver version) of a GPU.
- **Documented.** A name with no convention can use a prefix with the application name. The prefix
  must not be an existing OTel namespace [@otelSemconvNaming]. **Inferred:** the prefix is
  `skellytracker.`.

### 4.3 The API, the SDK and the time of a sample

- **Documented.** Status: the tracing API, SDK and protocol are stable. The metrics API and protocol
  are stable, and the metrics SDK is "mixed" [@otelSpecStatus].
- **Documented.** A library must use only the OTel API. With no SDK in the application, the API is a
  no-op [@otelLibraries].
- **Documented.** The observation of an asynchronous instrument holds a value, attributes and a
  context. It holds no time stamp [@otelPythonObservation]. The observations of one callback have the
  same time stamp [@otelMetricsApi]. **Inferred:** `LiveSample.perf_counter_ns` and
  `LiveSample.cpu_window_ns` do not pass through an observable instrument. The export gives the
  collect time, not the sample time.
- **Documented.** A span can take an explicit start time when the span "has already passed", and an
  explicit end time. A span can have links to other spans [@otelTraceApi]. **Inferred:** the trace
  API takes Unix-epoch times. The `anchor` of the timing header gives the offset from
  `perf_counter_ns` to `unix_ns`, so an adapter can convert `start_ns` and `end_ns`.
- **Documented.** `opentelemetry-api` 1.45.3 (2026-12-01) is "Production/Stable", needs
  Python >=3.10, and has the licence Apache-2.0 [@otelPythonApiPypi]. **Code:** the package pins
  Python `==3.13.18` (`pyproject.toml`).

## 5. What OTel would give, and what it would cost

### 5.1 What it would give

- **Inferred.** A developer could see the timing of freemocap, skellycam and skellytracker in one
  trace viewer, and the host metrics in one dashboard. This needs a backend that someone runs.
- **Inferred.** The facts with no convention (EP, ONNX Runtime, CUDA) could go on the resource as
  `skellytracker.*` attributes. A backend could then filter each metric and span by them.
- **Inferred.** The old tracker events have the shape of a trace: `task_id` is a span id, the first
  of `parent_task_ids` is the parent, and other parents are span links. The pipeline events have no
  parent field. Each event is one span of one node, with its images as attributes.
- **Inferred.** The ratio form of the records is the OTel unit `1`. The byte fields are the OTel
  unit `By`. Only the time fields need a conversion (ns to `s` for a duration, plus the epoch offset
  for a span).

### 5.2 What it would cost

- **Inferred.** No consumer gains with no backend. A desktop user of freemocap runs no Collector and
  no backend. **Not checked again:** the first research found no OTel package in freemocap,
  skellybench or skellycam.
- **Documented.** Each convention that fits is Development or RC (section 4.1). **Inferred:** an
  adapter must follow the renames by hand, and a test must check its names.
- **Documented.** `cpu.mode` is Required on `process.cpu.utilization` [@otelSemconvProcessMetrics].
  **Code:** `ProcessSample.cpu_utilization` is one total. **Inferred:** an adapter needs a record
  change (user and system values), or it breaks the Required rule and documents the break.
- **Inferred.** `GpuInfo.key` is the PCI bus id when one exists. A certification report must hold no
  bus address ([package rules](../skellytracker/AGENTS.md#onnx-runtime)). An adapter that exports
  `hw.id` must use the device key of
  [ADR-P1F3](../decisions/entries/P1F3-hardware-probe-devices-and-multi-gpu.md) item 5, not the bus
  id.
- **Inferred.** A resource detector of the SDK can add the host name. An adapter must not turn on
  such a detector. Not checked in the SDK source of 1.45.3.
- **Not recorded.** Under the start method `fork` on Linux, a worker that forks after the parent
  sets the SDK exported a second, frozen copy of the parent metrics. An application must set the SDK
  only after the workers start, use `spawn`, or shut the provider down in the child.
- **Not recorded.** With beartype 0.22.9, an annotation with `opentelemetry.util.types.Attributes`
  in a package that calls `beartype_this_package()` made the SDK drop the metric. beartype 0.23.1 did
  not fail. **Code:** the package now pins `beartype==0.23.1`. A test with the SDK installed must
  show that each instrument gives data points, because with only the API no callback runs.
- **Not recorded.** The import cost of `opentelemetry-api` was small. It was checked on Python 3.12,
  not on 3.13.18.

## 6. Options

| Option | What it is | Result of the research |
|---|---|---|
| A | No OTel. Plain records. | Equal to B for the API. |
| B | Plain records with units that convert to OTel by a fixed scale. No dependency. | **This is the state of the code today** (section 2). Recommended. |
| C | B, plus an optional extra with `opentelemetry-api` only, and one module that gives observable instruments over `LiveSampler` and `skellytracker.*` resource attributes from the records. The application owns the SDK and the exporter. | Only when the event of section 7 occurs. |
| D | OTel is the main interface of `core.metrics`. | Do not build. Each consumer then needs an SDK and a converter back to its own JSON. A worker with no SDK records to the no-op API with no warning (inferred from [@otelLibraries]). |

**Inferred.** The timing half of option C belongs in the application, not in this package. The
timing events of all workers reach one place only in the application, and the application owns the
start method of its workers.

## 7. Result: do not build

Do not add OTel now. The records stay plain frozen dataclasses, and the package adds no OTel
dependency. The reasons: no consumer has a backend, no convention that fits is Stable, and the sample
time does not pass through an observable instrument.

These events would change the result:

1. A named developer or a consumer (for example freemocap) asks for an OTel export, with a use case,
   for example a profile across freemocap, skellycam and skellytracker.
2. freemocap adds the OTel SDK for its own reasons. The adapter then has an SDK and an exporter to
   use.
3. The `system.*`, `process.*` and `hw.gpu.*` conventions of section 4.1 become Stable.

## 8. Next step

Do these steps only after event 1 or 2 of section 7.

1. **Write the use case.** Name the user, the backend and the data (metrics, spans or both).
2. **Decide the open points in a decision entry.** The place of the adapter (this package or the
   application), the value of `hw.id` (the device key), and the `cpu.mode` choice (section 5.2).
3. **Measure, with a script in `scripts/` of a new decision entry.** On Python 3.13.18:
   - the import cost of `opentelemetry-api` in a package that calls `beartype_this_package()`;
   - a callback test with `opentelemetry-sdk` installed: each instrument gives data points;
   - the `fork` test on Linux: no worker exports a copy of the parent metrics;
   - the resource: no host name and no path in the export.
4. **Apply the stop rule.** Do not build if any of these is true:
   - no user names a backend that they run;
   - the import of `skellytracker` loads OTel when the extra is not installed;
   - the export holds a host name, a user name, a path or a bus address;
   - the `fork` test shows a duplicate stream, and the application cannot prevent it.

## Sources

All URLs were read on 2026-12-02. A tool fetched each page and returned a summary. Thus a quoted text
can differ from the page. The worker must read each page again before a decision. The entries are in
[`references.bib`](references.bib).

Project entries (relative links above):
[ADR-0XW9](../decisions/entries/0XW9-entry-points-layout-guard-test-and-session-code.md),
[ADR-J4SH](../decisions/entries/J4SH-pipeline-api-second-consolidation.md),
[ADR-P1F3](../decisions/entries/P1F3-hardware-probe-devices-and-multi-gpu.md),
[ADR-K8Q0](../decisions/entries/K8Q0-platform-rulings-of-2026-11-19.md),
[ADR-BZ7X](../decisions/entries/BZ7X-onnx-runtime-telemetry-switch-and-scan.md),
[ADR-0030](../decisions/entries/0030-no-private-data.md).
