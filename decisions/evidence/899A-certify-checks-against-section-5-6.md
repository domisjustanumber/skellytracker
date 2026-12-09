# Audit: the 80 entries of `certify_checks.yaml` against section 5.6 of `report-format.md`

The lines are of the commit `13a44483` of this repository and of the commit of `report-format.md` that the entry names. A sub-agent read the code. No test and no certify run ran.
Paths below are relative to the skellytracker root, except `report-format.md`, which is in `../skellycertify/`.
Rules 4, 7 and 8 are out of scope (a count of the check list and a test cover them).

Two causes are shared by many entries. They are defined once here, and the table cites them:

- **X1** (rule 5): all `<label>:jpeg:<name>` checks run in one child. When that child crashes or times out, none of the planned sub-rows gets a row or a reason code. Only `<label>:jpeg` gets one.
- **X2** (rule 5 and level rule 5): on DirectML, `frame_upload` and `output_binding_forms` can cause a device-lost error (`0x887A0005`). They run in the same child, and before, `device_handover`, `device_mapping` and the four `pipeline_amd_ep.*` checks.

## 1. Table

Columns: R1, R2, R3, R5, R6 and Lvl (the level rules). Each cell is `ok`, `FAIL` or `doubt`.

| Name(s) | Level | R1 | R2 | R3 | R5 | R6 | Lvl | Reason for each non-ok cell |
|---|---|---|---|---|---|---|---|---|
| `cpu:video`, `cpu:live` | quick, full | ok | ok | ok | ok | ok | ok | - |
| `<label>:probe`, `<label>:live`, `<label>:pair`, `<check>:exit`, `mediapipe:smoke` | quick (+full) | ok | ok | ok | ok | ok | ok | - |
| `<label>:video` | quick, full | ok | ok | ok | ok | ok | doubt | Lvl: at quick, the row writes a performance figure, `speed_against_cpu`. Performance is the aim of full (F8). |
| `<label>:jpeg-decode` | quick | ok | ok | ok | ok | ok | ok | - |
| `<label>:jpeg-preprocess` | quick | ok | ok | doubt | ok | ok | ok | R3: it uses the product graph builder. But the run is not the product run: host feeds and `session.run`, fp32, `pixels` kept, not `run_preprocess` with IO bindings (F5). |
| `<label>:pipeline-<n>` | full | ok | ok | ok | ok | ok | ok | - |
| `<label>:jpeg` | full | ok | ok | ok | ok | ok | ok | - |
| `cpu_decode.baseline_420`, `.baseline_422`, `.baseline_444`, `.progressive`, `.grayscale`, `.no_dht`, `.size_320x240`, `.size_640x480`, `.size_1280x720`, `.size_1920x1080`, `.size_720x1280` (11) | full | doubt | ok | ok | doubt | ok | ok | R1: a round trip through one libjpeg build. OpenCV encodes and decodes the same synthetic image. Only the libjpeg-turbo build of the OpenCV wheel depends on the system (F3). R5: X1. |
| `cpu_decode.rotation_0` | full | FAIL | ok | ok | doubt | ok | ok | R1: an identity by construction. Both sides are the same array (F1). R5: X1. |
| `cpu_decode.rotation_90`, `.rotation_180`, `.rotation_270` | full | doubt | ok | ok | doubt | ok | ok | R1: `cv2.rotate` against `np.rot90` on one decoded array, a fixed pixel permutation (F2). R5: X1. |
| `cpu_decode.no_soi_refused` | full | FAIL | ok | ok | doubt | ok | ok | R1: a pure Python `bytes.startswith` decides it (F1). R5: X1. |
| `cpu_decode.truncated` | full | doubt | ok | ok | doubt | ok | ok | R1: the same libjpeg build as for the other CPU decode checks (F3). R5: X1. |
| `gpu_decode.baseline_420`, `.baseline_422`, `.baseline_444`, `.progressive`, `.grayscale`, `.rotation_0`, `.rotation_90`, `.rotation_180`, `.rotation_270`, `.size_320x240`, `.size_640x480`, `.size_1280x720`, `.size_1920x1080`, `.size_720x1280`, `.batch_1`, `.batch_3`, `.batch_6`, `.no_dht_refused`, `.truncated_420`, `.truncated_422` (20) | full | ok | ok | ok | doubt | ok | ok | R5: X1. |
| `gpu_decode.no_soi_refused` | full | FAIL | ok | ok | doubt | ok | ok | R1: the buffer never reaches nvJPEG. The Python SOI check decides it (F1). R5: X1. |
| `preprocess_graph.yolox_person`, `.yolox_person_mixed_sizes`, `.rtmw_wholebody133`, `.rtmw_wholebody133_mixed_sizes` (4) | full | doubt | doubt | FAIL | doubt | ok | ok | R3: the product never runs the graph on the CPU EP (F4). R1: a CI test already checks the same thing (F4). R2: the result changes no behaviour of the product. R5: X1. |
| `preprocess_graph_ep.yolox_person`, `.yolox_person_mixed_sizes`, `.rtmw_wholebody133`, `.rtmw_wholebody133_mixed_sizes`, `.node_placement` (5) | full | ok | ok | doubt | doubt | ok | ok | R3: a different run path than the product, as for `jpeg-preprocess` (F5). R5: X1. |
| `preprocess_graph_ep.device_handover` | full | ok | ok | ok | doubt | ok | ok | R5: X1. It uses the product functions `run_preprocess`, `run_bound` and `upload_frame`. |
| `pipeline.cpu_preprocess_no_frame_warning`, `pipeline.cpu_ep_auto_no_frame_warning` | full | FAIL | ok | ok | doubt | ok | ok | R1: logic in Python code decides it, and unit tests already cover it (F6). R5: X1. |
| `pipeline.gpu_auto_vs_cpu`, `pipeline.repeat_equal` | full | ok | ok | ok | doubt | ok | ok | R5: X1. |
| `preprocess_graph_amd_ep.yolox_person`, `.yolox_person_mixed_sizes`, `.rtmw_wholebody133`, `.rtmw_wholebody133_mixed_sizes`, `.rtmw_wholebody133_far_corner_roi`, `.node_placement` (6) | full | ok | ok | doubt | doubt | ok | ok | R3: a different run path than the product (F5). R5: X1. |
| `preprocess_graph_amd_ep.frame_upload`, `.output_binding_forms` | full | ok | ok | doubt | doubt | ok | doubt | R3: they probe forms that the product does not use on DirectML (F5). R5: X1 and X2 (F7). Lvl: an experimental check where its failure can spoil later checks. On `amdgpu` and `migraphx`, the device-class filter does not apply (F7). |
| `preprocess_graph_amd_ep.device_mapping` | full | ok | ok | doubt | doubt | ok | ok | R3: it binds device ids 1 and 2, which the product never does. R5: X1, and it runs after the device-lost risk of X2. |
| `preprocess_graph_amd_ep.device_handover`, `pipeline_amd_ep.gpu_preprocess_no_frame_warning`, `.gpu_vs_cpu_preprocess`, `.auto_cpu_preprocess_no_warning`, `.repeat_equal` (5) | full | ok | ok | ok | doubt | ok | ok | R5: X1, and they run after the device-lost risk of X2 (F7). |
| `suite:<slug>` | full | ok | ok | ok | ok | doubt | ok | R6: `details.suite.sections.<slug>.summary` is a composed sentence, not fixed words (F9). |
| `suite:<slug>:<name>` | full | doubt | doubt | ok | ok | ok | ok | R1: `suite:checkout:checkout` depends on the state of the clone, not on the system. R2: `onnx-stack` is always `record-only` with no reason and no numbers, and `eps-state` is `pass` unless the call raises (F9). |

Totals (80 entries):

| Rule | ok | FAIL | doubt |
|---|---|---|---|
| R1 | 55 | 5 | 20 |
| R2 | 75 | 0 | 5 |
| R3 | 61 | 4 | 15 |
| R5 | 12 | 0 | 68 (all from X1; 7 also from X2) |
| R6 | 79 | 0 | 1 |
| Level | 77 | 0 | 3 |

## 2. Findings

### F1. Rule 1 FAIL: the answer cannot differ between systems

Contract: `report-format.md:1257`: "1. The answer can be different on a different system or hardware. When the answer is the same on". The sentence ends at `:1258-1259`: "each system, the test is a normal test of the test suite of the package (CI). It is not a certify check."

- **`cpu_decode.rotation_0`.**
  - `skellytracker/core/decode/certification.py:275`: `expected = np.rot90(cpu.decode_jpeg(data), k=-rotation // 90)  # clockwise`
  - `skellytracker/core/decode/certification.py:276`: `found = cpu.decode_jpeg(data, rotation)`
  - `skellytracker/core/decode/cpu.py:22`: `return image if code is None else cv2.rotate(image, code)`
  - With 0, `turn` returns the decode unchanged, and `np.rot90(k=0)` is the same decode. So both sides are the same pixels on every system. The check always passes.
- **`cpu_decode.no_soi_refused`.**
  - `skellytracker/core/decode/certification.py:283`: `cpu.decode_jpeg(data[2:])`
  - `skellytracker/core/decode/cpu.py:34`: `if not starts_as_jpeg(buffer):`
  - `skellytracker/core/decode/cpu.py:16`: `return buffer.startswith(b"\xff\xd8")`
  - Pure Python decides the refusal. OpenCV is never called.
- **`gpu_decode.no_soi_refused`.**
  - `skellytracker/core/decode/certification.py:730`: `("gpu_decode.no_soi_refused", lambda: gpu_must_refuse(source("baseline_420")[1][2:])),`
  - `skellytracker/core/decode/nvidia.py:177`: `index = [i for i, buffer in enumerate(buffers) if starts_as_jpeg(buffer)]`
  - The buffer never goes to nvImageCodec, so the GPU and the driver play no part.
- **`pipeline.cpu_preprocess_no_frame_warning` and `pipeline.cpu_ep_auto_no_frame_warning`.**
  - `skellytracker/core/decode/certification.py:737`: `("pipeline.cpu_preprocess_no_frame_warning", lambda: no_frame_warning(ep_key or "cpu", "cpu")),`
  - `skellytracker/core/decode/certification.py:738`: `("pipeline.cpu_ep_auto_no_frame_warning", lambda: no_frame_warning("cpu", "auto")),`
  - Fixed sets decide whether the warning comes:
    - `skellytracker/core/pipelines/_runtime/onnx_model.py:31`: `GRAPH_EPS = frozenset({"cuda", "trt-rtx", "directml"})`
    - `skellytracker/core/pipelines/_runtime/onnx_model.py:34`: `GRAPH_DEFAULT_EPS = frozenset({"cuda", "trt-rtx"})`
  - Unit tests already check the same outcome:
    - `skellytracker/tests/pipelines/test_gpu_preprocess.py:405`: `def test_a_run_on_the_cpu_ep_gives_no_warning_preprocessed_on_cpu(root: Path, bound_runs: list[int]) -> None:`
    - `skellytracker/tests/pipelines/test_gpu_preprocess.py:500`: `def test_preprocess_cpu_on_a_graph_ep_builds_no_graph_uploads_no_frame_and_gives_no_warning(`
  - On a GPU label with `preprocess="cpu"`, no decoder opens and no graph builds. So the result is fixed by logic, and a CI test is the right place for it.

### F2. Rule 1 doubt: `cpu_decode.rotation_90/180/270`

Contract: `report-format.md:1257` (quoted in F1).

- The same lines as F1: `certification.py:275-276` and `cpu.py:22`.
- The check compares `cv2.rotate` with `np.rot90` on one decoded array. Both are exact permutations of the pixels. Only a broken `cv2.rotate` in the OpenCV build of one system could change the answer.

### F3. Rule 1 doubt: the CPU decode closeness checks and `cpu_decode.truncated`

Contract: `report-format.md:1257`.

- `skellytracker/core/decode/certification.py:222`: `ok, encoded = cv2.imencode(".jpg", image, params)`
- `skellytracker/core/decode/certification.py:257`: `found = cpu.decode_jpeg(data)`
- One OpenCV wheel encodes and decodes the same image. The only part that depends on the system is the libjpeg-turbo build and the SIMD path of that wheel on that OS and architecture. That part is real, so the result is a doubt and not a FAIL. **Your suspicion is partly wrong:** these checks are not NumPy-only. They do exercise OpenCV's libjpeg.

### F4. Rule 3 FAIL and rule 1 doubt: `preprocess_graph.*` on the CPU EP

Contract: `report-format.md:1262`: "3. The check runs the code path of the product. It does not run a second implementation."

- `skellytracker/core/decode/certification.py:733`: `*[(f"preprocess_graph.{n}{m}", lambda n=n, m=m: graph_check(n, bool(m), "cpu")) for n in SIDECARS for m in ("", "_mixed_sizes")],`
- `skellytracker/core/pipelines/_runtime/onnx_model.py:31`: `GRAPH_EPS = frozenset({"cuda", "trt-rtx", "directml"})`. `cpu` is not in it, and the docstring at `:35` says "A test adds `cpu` to run the graph path on the CPU EP."
- So the product never runs the preprocess graph on the CPU EP. The check runs a path that only the tests take.
- Rule 1: a CI test already checks the same thing.
  - `skellytracker/tests/processing/test_preprocess_graph.py:3`: "Each built configuration runs on the CPU EP. Its `pixels` output must agree with `resize_image`"
  - The only part that could differ by system is the CPU kernel of ONNX Runtime for each instruction set.
- Rule 2: the result changes no behaviour of the product on that system.

### F5. Rule 3 doubt: the graph checks build the product graph but do not run it the way the product runs it

Contract: `report-format.md:1262` (quoted in F4).

The check:

- `skellytracker/core/decode/certification.py:410`: `graph = build_preprocess_graph(model, SIDECAR_SIZE, "fp32", sources, batch)`
- `skellytracker/core/decode/certification.py:433`: `tensor, pixels = session.run(["tensor", "pixels"], feeds)`

The product:

- `skellytracker/core/pipelines/_runtime/sessions.py:234`: `graph = build_preprocess_graph(model.sidecar, model.size, plan.precision, sources, batch)`
- `skellytracker/core/pipelines/_runtime/sessions.py:235`: `graph.graph.output.remove(next(output for output in graph.graph.output if output.name == "pixels"))`
- `skellytracker/core/eps/session.py:154`: `bound.bind_output("tensor", device_type, device_id)`. This line is in `run_preprocess`, which binds GPU frames.

What differs:

- The check uses fp32. The product uses the plan precision.
- The check keeps `pixels`. The product removes it.
- The check gives host numpy feeds through plain `run`. The product uses IO bindings with frames in device memory.

This is not a second implementation, but it is not the run path of the product either. It matters most for `jpeg-preprocess`: a stored `fail` of that check turns off the GPU preprocess of the product.

The same doubt applies to the AMD checks that probe forms the product does not use:

- `frame_upload` uploads to `dml`, but the product gives host frames on DirectML.
- `output_binding_forms` tries `bind_ortvalue_output`.
- `device_mapping` binds device ids 1 and 2.
- `skellytracker/core/decode/certification.py:615`: `others = [other for other in (0, 1, 2) if other != device_id]`

### F6. Rule 1 FAIL: the two frame-warning checks

Contract: `report-format.md:1257`. The evidence is in F1.

### F7. Rule 5 doubt and level rule 5 doubt: a DirectML device-lost in a shared child (X2)

Contract:

- `report-format.md:1266`: "5. The check cannot spoil the run. It has a time limit (2.5, "Time limits"). A"
- `report-format.md:1290`: "the level `full`. The package puts it where its failure cannot spoil the rest of"

Evidence:

- `skellytracker/core/decode/certification.py:571`: `except Exception as error:  # noqa: BLE001 - a graph that cannot read the uploaded frame is a recorded fact (Intel UHD 770: device removed)`
- `CERTIFY.md:214`: "Then section 4 can print two error lines of DirectML with the words `device-lost` and the code". It continues at `:215`: "`0x887A0005`, because each check tries a form of DirectML memory that does not work on each GPU."
- The run order, from `skellytracker/core/decode/certification.py:746-753`:
  - `:746`: `("preprocess_graph_amd_ep.frame_upload", amd_scored(amd_upload)),`
  - `:747`: `("preprocess_graph_amd_ep.device_handover", amd_scored(amd_handover)),`
  - `:748`: `("preprocess_graph_amd_ep.output_binding_forms", amd_scored(amd_binding_forms)),`
  - `:749`: `("preprocess_graph_amd_ep.device_mapping", ...`
  - `:750-753`: the four `pipeline_amd_ep.*` checks.
- All of these run in one child process.

Why it is a doubt:

- If the D3D12 device of the adapter is shared in the process and stays removed after the error, each later DML check in that child can fail or raise for a reason that is not its own. I did not verify this (see "Not checked").
- With `judged` True, such a check gives a judged `fail`.
- The device-class filter applies only on `directml`:
  - `skellytracker/core/decode/certification.py:106`: `if integrated is True and ep_key == "directml" and name in DEDICATED_ONLY:`
- The list entry gives `device_classes: [dedicated GPU]` for `runs_on: [directml, amdgpu, migraphx]`. So on an integrated AMD GPU with `amdgpu` or `migraphx`, the check still runs.
  - Contract: `report-format.md:1365`: "(5.7) gives its device classes. The check does not". It continues at `:1366`: "run on a device of another class, and the report has no row of it for that device (rule 1)."
  - The list documents this choice (`device_filter`, ADR-8N03 item 7).
- `risks` is always empty: `skellytracker/certification.py:157`: `plan = {"package": PACKAGE, "kind": level, "seconds_estimate": 0, "total": 0, "risks": [], "downloads": [],`. I could not tell whether a device-lost counts as "can block a device".

### F8. Level doubt: `<label>:video` writes a speed figure at quick

Contract:

- `report-format.md:1280`: "- It answers "does this work at all" (2.7, "Aims")."
- `report-format.md:319`: "- The level `full` shows how well things perform."

Evidence:

- `skellytracker/certification.py:1228`: `**({} if full else {"speed_against_cpu": certification.speed_against_cpu(run["ms"], reference["cpu_ms"])})}`
- The figure is a record only, and it never changes the result. It is a performance figure in a quick row. This is minor.

### X1. Rule 5 doubt: a crash or timeout of the JPEG child drops each planned sub-row

Contract:

- `report-format.md:1267`: "failure gives a reason code, never a crash of the run. The check puts back each thing that it"
- `report-format.md:257`: "`total` is the count of the checks that the run will do, a whole number, 0 or more. It is the count of"

Evidence:

- `skellytracker/certification.py:1487`: `return verification.spawn_child(_jpeg_full_child, (key, device_key, tuple(names), judged), timeout=JPEG_FULL_TIMEOUT_SECONDS,`. The limit is 600 s for the whole group.
- `skellytracker/certification.py:1528`: `row.update(result="fail", reason=CHILD_FAILURES.get(code, code), **_error_of(found))`
- `skellytracker/certification.py:1532`: `return stored({}, not_run, "fail")`. The function returns before the sub-rows are inserted at `:1546`.

Why it is a doubt:

- Only `<label>:jpeg` gets `crashed` or `timed-out`. Each `<label>:jpeg:<name>` that the plan counted in `total` gets no row and no reason code.
- One hang, for example a DML call, removes the results of up to 60 checks.
- This may be better classed as a defect against 2.6 `total` and 5.8 rule 1 than against 5.6 rule 5.

### F9. Rules 1, 2 and 6 doubt: the suite

Contract: `report-format.md:1269`: "6. Its result holds no private data, and it fits the format: fixed words, numbers and reason codes"

Evidence:

- `skellytracker/tests/certify_suite/certify_platform.py:654`: `"sections": {r["slug"]: {"summary": r["summary"], "seconds": r["seconds"], "details": r["details"]} for r in results},`
- `skellytracker/tests/certify_suite/certify_platform.py:267`: `summary = (f"commit {(facts['commit'] or 'none')[:12]}, tree {'clean' if facts['clean'] else 'modified' if facts['clean'] is False else 'unknown'}; "`

The report keeps this composed sentence. It holds no private data that I found, but it is not fixed words.

Rule 1:

- `skellytracker/tests/certify_suite/certify_platform.py:169`: `return check("checkout", "record-only" if reasons else "pass", reasons[0] if reasons else None, reasons=reasons), facts`
- The state of the clone decides this, not the system. The package block `tree_modified` already records it.

Rule 2:

- `skellytracker/tests/certify_suite/certify_platform.py:260`: `checks.append(check("onnx-stack", "record-only"))`. The row is always the same, so it carries no information. The facts go to `details`.
- `skellytracker/tests/certify_suite/certify_hardware.py:428`: `checks.append({"name": "eps-state", "result": "pass", "reason_code": None})`. It passes whenever the call does not raise.

### Suspicions that were wrong

- **"A JPEG check writes error text."** Wrong. The report copies no `detail`: `skellytracker/certification.py:1539`: `check = {"name": f"{label}:jpeg:{item['name']}", "result": item["result"],`, and `numbers` passes through `_numbers()` at `:1400-1401`. `_error_text` stays in the child result only.
- **"The children leave unclean-exit markers in the EP store."** Wrong. `skellytracker/core/eps/exits.py:66`: `if gate.certification_active() or _exit_requested or gpu is None:`
- **"The quick level can download."** Wrong. `mediapipe:smoke` checks the cache first: `skellytracker/core/eps/certification.py:359`: `if not assets.cached_model_path(assets.HOLISTIC_MODEL_URL).exists():`
- **"The field-test opt-in is not put back."** Wrong. It stays only with a stored pass: `skellytracker/certification.py:998`: `if temporary and not kept:  # the opt-in stays only with a stored pass`
- **"The GPU decode checks run a second implementation."** Wrong. They call the product `NvJpegDecoder`, and the reference is the product `cpu.decode_jpeg`: `skellytracker/core/decode/certification.py:344` and `:350`.
- **Time limits.** Each child has one:
  - `verification.TIMEOUT_SECONDS` 180 s for the probe.
  - `WIDE_TIMEOUT_SECONDS` 600 s for the sessions and MediaPipe.
  - `TIMING_TIMEOUT_SECONDS` 900 s for the timings.
  - 120 s for the quick JPEG checks and 600 s for the full JPEG checks.
  - At quick, each limit is cut to the budget left (`skellytracker/certification.py:647-649`).
  - `spawn_child` kills the process tree (`skellytracker/core/eps/verification.py:60-76`).
  - The suite has a limit for each section (`skellytracker/tests/certify_suite/certify_platform.py:336-342`).

## 3. Not checked

- **Whether a DirectML device-lost in one child poisons the later DML sessions of that child (F7).** This depends on whether D3D12 shares one device for each adapter in a process, and on how ONNX Runtime's DML EP creates its device. I cannot verify that on this system without a run, and the task did not allow one.
- **Whether a hang of nvImageCodec or nvJPEG (`jpeg-decode`, `gpu_decode.*`) can block the GPU for other processes after the kill.** If it can, the check would need a `risks` sentence and the order rule. `NvJpegDecoder.open` bounds only its own self-test (`skellytracker/core/decode/nvidia.py:31`, `SELF_TEST_TIMEOUT_S = 10.0`).
- **Whether the quick budget (65 s) fits the share of the 2-minute app limit.** That needs real timings. The estimates are marked "not calibrated" (`skellytracker/certification.py:61-65`).
- **The OS method parsers of `certify_hardware.py` (`run_method`, `compare`).** I checked them only through their allowlist docstring. I did not read each parser for private fields.
- **Each `suite:<slug>:<name>` of section 3 (`test_pack`, `test_builtin`).** I read only `section_eps`. I did not trace the results of each install and verify for rule 6.
