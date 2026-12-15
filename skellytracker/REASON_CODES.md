# Reason codes of skellytracker

This file is the list of the reason codes of `skellytracker.certify()`
([ADR-P0JZ](../decisions/entries/P0JZ-certify-contract-in-each-package.md)).
The contract `report-format.md` of the repository `skellycertify` owns the common codes, and section 5.4
of the contract asks each package to keep the list of its own codes.
Add a code to this list, and its text to [Texts for the person](#texts-for-the-person), in the commit that adds the code to a check.
The list holds the codes of the levels `quick` and `full`, and the codes of the certify suite
`skellytracker/tests/certify_suite/certify_platform.py` (see [The certify suite](#the-certify-suite)).

## Texts for the person

The table `Checks that did not pass:` of a report file shows these texts (section 5.4 of the contract, format 1.12.0;
[ADR-A0Z2](../decisions/entries/A0Z2-certify-format-1-13-0-facts-texts-and-host-fields.md)). freemocap reads this table
from the installed package: keep the header of the table, and write each code in its own row. A text that starts with
`A note for the team` gives no row. A text has at most 200 characters, and no `|`, `<` or address. The texts of the
common codes are those of section 5.3 of the contract. A code that is not in this table shows as `did not pass a check`.
A code is fixed: an exception with no code of this package gives `raised` (format 1.13.0-alpha.3). A code of `evidence.reasons`, `summary` or `cleanup` only has
no text. `module` in a text is the EP or MediaPipe, as in the column `Module`.

| Code | Text for the person |
|---|---|
| `timed-out` | The check took longer than its time limit. |
| `crashed` | The check stopped with an error. |
| `bad-output` | The check gave a result that cannot be read. |
| `hung-at-exit` | The check did not close after it finished. |
| `cancelled` | The run was cancelled before this check ended. |
| `not-selected` | This check was not selected for the run. |
| `over-budget` | The time limit of the run ended before this check. |
| `abandoned` | A note for the team: no row. |
| `no-check` | No JPEG check gave a result. |
| `no-result` | The check gave no result. |
| `test-media-missing` | The test frames file is missing or damaged. |
| `models-missing` | A model file or a part that this check needs is not on this system. |
| `video-not-passed` | The video check did not pass, so this check did not run. |
| `cpu-reference-missing` | The video check on the CPU did not pass, so there was no result to compare with. |
| `probe-not-passed` | The first check on the GPU did not pass, so this check did not run. |
| `gpu-not-usable` | This module cannot use the selected GPU. |
| `ep-os` | This module does not run on this operating system. |
| `ep-no-device` | This system has no GPU that can run this module. |
| `ep-cc-too-low` | This GPU is too old for this module. |
| `ep-driver-too-old` | The GPU driver is too old. Update the driver. |
| `ep-gfx-target-unknown` | The GPU driver does not give the type of this GPU. |
| `ep-gfx-target-unsupported` | This module does not support this type of GPU. |
| `ep-not-installed` | This module is not installed. |
| `ep-stale` | The installed files of this module are from another version. Install it again. |
| `probe-l2-failed` | The module did not start on this GPU. |
| `probe-l3-failed` | A small test model did not run correctly on this GPU. |
| `outputs-not-comparable` | The selected pipeline has no output that this check can compare. |
| `no-person-on-cpu` | The CPU found no person in a test frame. |
| `no-person` | The module found no person in a test frame. |
| `people-differ` | The module and the CPU found different people in a test frame. |
| `box-differs` | The module put a person in a different place than the CPU. |
| `scores-differ` | The module was much less sure of a body point than the CPU. |
| `no-point-to-compare` | No body point was clear enough to compare with the CPU. |
| `keypoints-differ` | The module put a body point in a different place than the CPU. |
| `not-finite` | The module gave a value that is not a valid number. |
| `partial-placement` | A part of the work ran on the CPU, not on the GPU. |
| `ok` | A note for the team: no row. |
| `over-limit` | The result is too different from the expected result. |
| `mismatch` | The result is not equal to the expected result. |
| `refused` | The GPU did not decode a valid JPEG image. |
| `not-refused` | The GPU decoded a JPEG image that it must refuse. |
| `warning-given` | The test run gave a warning that it must not give. |
| `decoder-not-opened` | The GPU JPEG decoder is installed, but it did not start. |
| `ep-not-present` | This module is not installed, or it cannot use the GPU. |
| `no-gpu-decode-on-ep` | A note for the team: no row. |
| `component-not-installed` | The GPU JPEG decoder is not installed. |
| `sidecar-not-available` | The description file of a model did not load. |
| `models-not-available` | The model files are not on this system. |
| `raised` | The check stopped with an error. |
| `recorded` | A note for the team: no row. |
| `unspecified` | The check gave no reason. |
| `no-isolated-store` | The test folder of the run was not ready, so this check did not run. |
| `differences-flagged` | A note for the team: no row. |
| `no-git` | A note for the team: no row. |
| `modified-tree` | A note for the team: no row. |
| `telemetry-on` | A note for the team: no row. |
| `python-mismatch` | This package does not support the installed Python version. |
| `packages-differ` | An installed package is missing or has a different version than the lock file. |
| `no-lock` | The lock file of the checkout is missing. |
| `tool-missing` | A tool of the operating system is missing. |
| `tool-failed` | A tool of the operating system stopped with an error. |
| `parse-failed` | The output of a tool of the operating system cannot be read. |
| `not-offered` | Windows does not offer this module for this system. |
| `catalog-raised` | The Windows list of modules gave an error, so this check did not run. |
| `install-offline` | The download of the module had no connection. |
| `install-hash-mismatch` | A downloaded file of the module was damaged. |
| `install-disk-full` | The disk has no space for the module. |
| `install-path-guard` | The folder path of the module is too long for Windows. |
| `install-failed` | The install of the module stopped with an error. |
| `install-cancelled` | The install of the module was cancelled. |
| `package-not-removed` | Windows did not remove the package of the module. |
| `cleanup-raised` | The removal of the package of the module stopped with an error. |
| `package-in-use` | An open app uses the package of the module. Close the app, then remove the package again. |
| `package-unknown` | The installed package of the module is not known, so nothing was removed. |
| `package-name-mismatch` | The package on this system is not the one that the run installed, so it stays. |
| `record-refused` | The install record of the module is not valid, so nothing was removed. |

## Common codes that this package uses

The format owns these codes (section 5.3 of the contract).

| Code | Where | Meaning |
|---|---|---|
| `timed-out` | check | The child process of the check ran longer than its time limit. |
| `crashed` | check | The child process ended with no result. The fact `exit_code` holds its exit code (format 1.13.0). |
| `raised` | check, `cleanup` | A setup step, a cleanup step or a pipeline run raised an exception that has no code of this package, for example `EpUnavailableError` or `DownloadError` (format 1.13.0-alpha.3, ADR-9BCA of skellyspecs). A setup step gives `not-run`. A pipeline run of `cpu:video`, `cpu:live`, `<ep>:video`, `<ep>:live` or `mediapipe:smoke` gives `fail`, and so does the roll-up `<label>:pair`. The fact `error` holds the class name with no module path, and the error number is a fact when the exception has one (see [Facts of a failure](#facts-of-a-failure)). The report never holds the message. |
| `hung-at-exit` | check `<name>:exit` | The child process gave its result and did not end. The package stopped it. |
| `cancelled` | check, `evidence.reasons` | The caller set `cancel`. |
| `over-budget` | check | Level `quick`: the check did not start, because its time estimate is more than the time that is left of `QUICK_BUDGET_SECONDS` (65 s), or the end of the budget stopped its child process. Its result is `not-run`. An EP check that is `not-run` stores no result. |
| `no-version` | `evidence.reasons` | `package.version` is not a SemVer version. |
| `no-commit` | `evidence.reasons` | The package does not know its commit. |
| `modified-tree` | `evidence.reasons` | `package.tree_modified` is not `false`: the source tree had a change of code that the commit does not hold, or the package does not know. In a checkout, the tree rule `certify-tree-rule.toml` decides what is code. A commit with no valid rule file and an install from a git URL give `null`. |
| `tree-not-checked` | `evidence.reasons` | `package.tree_modified` is `false`, but `package.tree_check` is not `git`, `record` or `manifest`: no check of this run proved it. The values of `_build_info.py` give this code when no `record` check ran, as in a frozen application ([ADR-C15Y](../decisions/entries/C15Y-certify-format-1-11-0-tree-rule-and-pair-check.md)). |

The function `certify()` never writes `gpu-busy`, `bad-output` or `partial-run`. It cannot see the
pipelines of an application. A quick check of a part of the EPs is complete for each EP that it checks.
The certify suite writes `bad-output`, `not-selected` and `partial-run`.

## Codes of this package

| Code | Where | Meaning |
|---|---|---|
| `abandoned` | check, `evidence.reasons` | The caller set `abandon`: the caller of the run is gone. Each check that a stop ended, or that did not end, is `not-run`. The run writes no report file and stores no local result. It replaces `cancelled` when both are set. |
| `no-check` | `evidence.reasons`, check `<ep>:jpeg` | The run had no EP to check and no `mediapipe:smoke`. For example, each GPU EP of this host has a reviewed pass: that is a correct quick run. On `<ep>:jpeg`: no check of the JPEG certification passed or failed. |
| `test-media-missing` | check `cpu:video`, `cpu:live`, `<ep>:video`, `<ep>:live`, `<ep>:pair`, `cpu:pipeline-<n>`, `mediapipe:smoke` | The test frames file of the package (the record `core/model_zoo/test_media/quick_frames.yaml`) is absent, or its sha256 is wrong. No level downloads it. When `test_media_dir` does not hold the file, the run uses the file of the package. A file in `test_media_dir` with a wrong sha256 also gives this code: the run never uses it. |
| `video-not-passed` | check `<ep>:live`, `<ep>:jpeg-decode`, `<ep>:jpeg-preprocess`, `<ep>:pipeline-<n>` | The check did not start, because the check `<ep>:video` did not pass. |
| `cpu-reference-missing` | check `<ep>:video`, `<ep>:pair` | The check did not start, because `cpu:video` did not pass. The comparison needs the frames of the CPU EP. |
| `reviewed` | `summary`, `details.skipped` | Level `quick`: the EP on the GPU has a reviewed pass for the version set of this release, so the run has no check for it. The summary item has the result `skipped`. It is a reason of the format for a summary item, not a reason of a check. The key `mediapipe:smoke` of `details.skipped` has it when a row of the list `mediapipe` of `ep_evidence.yaml` records a pass for this MediaPipe version, Python version and OS key. The `component` summary item `MediaPipe` then has the result `skipped` and this reason. |
| `not-installed` | `summary` | Level `quick`: MediaPipe is not installed. The check `mediapipe:smoke` is `not-run` with `models-missing`, and the `component` summary item `MediaPipe` has the result `skipped` and this reason. It is a reason of the format (format 1.6.0) for a `component` item only, not a reason of a check. |
| a code of `REASONS` | check `<ep>:jpeg-decode`, `<ep>:jpeg-preprocess`, `<ep>:jpeg`, `<ep>:jpeg:<name>` | A reason code of the JPEG certification, for example `component-not-installed` or `over-limit`. The tuple `REASONS` of `core/decode/certification.py` is the list, and the report writes each code with `-` in place of `_` (`_fixed_reason()`, format 1.13.0). [Reason codes of the JPEG certification](#reason-codes-of-the-jpeg-certification) gives each code. |
| a code of `REASONS` | check `<ep>:jpeg-decode`, `<ep>:jpeg-preprocess`, `<ep>:jpeg`, `<ep>:jpeg:<name>` | A reason code of the JPEG certification, for example `component_not_installed` or `over_limit`. The tuple `REASONS` of `core/decode/certification.py` is the list. [Reason codes of the JPEG certification](#reason-codes-of-the-jpeg-certification) gives each code. |
| `no-result` | check `<ep>:jpeg-decode`, `<ep>:jpeg-preprocess` and each check of a pipeline run | The child process of the check ended, but it gave no result for this check. |
| `gpu-not-usable` | check | The caller named the EP and a GPU with the option `device`, and the EP cannot use that GPU. |
| `ep-<code>` | check | The EP cannot run on this host. `<code>` is the reason code of the EP state, or the state: `ep-os`, `ep-no-device`, `ep-cc-too-low`, `ep-driver-too-old`, `ep-gfx-target-unknown`, `ep-gfx-target-unsupported`, `ep-not-installed`, `ep-stale`. The quick check installs nothing. |
| `probe-l2-failed` | check `<ep>:probe` | The EP did not register, or it lists no device for the GPU. |
| `probe-l3-failed` | check `<ep>:probe` | The trial session on the probe model failed: a node is not on the EP, or the output differs from the CPU EP. |
| `probe-not-passed` | check `<ep>:video`, `<ep>:jpeg` | The check `<ep>:video` or the JPEG certification did not start, because the probe did not pass. |
| `models-missing` | check `cpu:video`, `cpu:live`, `<ep>:video`, `cpu:pipeline-<n>`, `mediapipe:smoke` | A model file or an extra of the pipeline is not on this host. No level downloads a model. On `mediapipe:smoke`: MediaPipe is not installed, or its model file is not in its cache. |
| `outputs-not-comparable` | check `cpu:video`, `cpu:live`, `<ep>:video` | The pipeline has no output `boxes` or no output `wholebody`. The checks need the two. |
| `no-person-on-cpu` | check `cpu:video` | The CPU EP found no person on a test frame. |
| `no-person` | check `<ep>:live`, `mediapipe:smoke` | The EP, or MediaPipe, found no person on a test frame. |
| `people-differ` | check `<ep>:video` | The EP and the CPU EP found a different set of persons on a frame. |
| `box-differs` | check `<ep>:video` | A box IoU is less than `box_iou_min`. |
| `scores-differ` | check `<ep>:video` | Frame 0 only: a keypoint score on the EP is much lower than on the CPU EP. |
| `no-point-to-compare` | check `<ep>:video` | Frame 0 only: no keypoint has a score of `score_min` or more in the two results. |
| `keypoints-differ` | check `<ep>:video` | Frame 0 only: a keypoint is farther than `keypoint_box_fraction_max` of the box diagonal from the CPU EP result. On a later frame, the keypoint difference is a record only. |
| `not-finite` | check `<ep>:video`, `<ep>:live`, `cpu:live`, `mediapipe:smoke` | On `<ep>:video`: a value of the EP result is not finite where the CPU EP result is finite. On `<ep>:live` and `cpu:live`: a box of a person, or a point with a score, is not finite. On `mediapipe:smoke`: a point that MediaPipe found has a value that is not finite, or a score is not finite. A missing point has NaN values: that is normal. |
| `partial-placement` | check `<ep>:video` | Some nodes of the pipeline ran on the CPU EP, not on the EP. |


## Fixed values in `numbers`

| Field | Values | Meaning |
|---|---|---|
| `speed_against_cpu` | `faster`, `slower`, `similar` | Level `quick` only: the warm call of the pipeline on the EP against the warm call on the CPU EP, in the check `<ep>:video` (`ep_ms` of the check, `cpu_ms` of `cpu:video`: the fastest call after the first). `similar` is within 20 %. It is a record only. At the level `full`, a check `<ep>:pipeline-<n>` gives `against_cpu`: its median over the median of the CPU EP. |
| `error`, `<form>.error` | the class name of an exception | A check that caught an exception: the class name with no module path, of the type `class-name` of skellyspecs (`error_numbers()` of `core/errors.py`). The same check writes the error number as an integer when the exception has one: `hresult` on Windows (the unsigned 32-bit value, for example `2289696773` for `0x887A0005`), `errno` of an `OSError` on Linux and macOS, or `code`, the return code of the library. It never writes the message text. |

A number that is the same in each row of a run is in `details` one time, not in `numbers` (rule 6 of section 5.8 of
the contract): `details.frames` (the count of the test frames of each session check), `details.thresholds` (the
thresholds of `<ep>:video`, and `probe_max_abs_diff`: the limit of `max_abs_diff` of `<ep>:probe` for each EP key),
`details.full` (the camera counts and the calls of the timings) and `details.jpeg` (the limits and the constants of
the JPEG checks: `limit`, `limit_mean`, `frames`, `kept_ratio` and `other_ids` as one value, and
`max_difference_limit` (the resize limit of `max_difference` of a preprocess graph check), `buffers`, `items`,
`repeats` and `nodes` by the name of the check when the checks have different values). `people_cpu` of frame 0 is in
`cpu:video` one time.
A flag is a boolean, and "no value" is null. A failure on one frame or one repeat keeps the numbers of that item.

## Facts of a failure

From the format 1.13.0, a check with the result `fail` writes its facts in `facts`, not in `numbers` (rule 9 of section
5.8 and section 5.9 of the contract). From 1.13.0-alpha.3, a check with a reason writes them too, whatever its result,
for example a `not-run` setup step that raised (ADR-9BCA of skellyspecs). The facts tell why the check failed. The
measurements stay in `numbers`. `_failure_facts()` of `skellytracker/certification.py` moves them. The field
`failure_facts` of `core/eps/certify_checks.yaml` gives the facts of each check. A fact with no value is absent. A row
with no reason that is not `fail` keeps these values in `numbers`.

| Fact | Meaning |
|---|---|
| `error` | The class name of the exception with no module path, of the type `class-name` of skellyspecs (`error_numbers()` of `core/errors.py`). It never holds the message text. |
| `hresult`, `errno`, `code` | The error number when the exception has one: the unsigned 32-bit value on Windows, for example `2289696773` for `0x887A0005`; `errno` of an `OSError` on Linux and macOS; or the return code of the library. |
| `exit_code` | The exit code of the child process of the check or of the section. |
| `failed_index` | The index from 0 of the first frame or repeat that failed (`failed_frame`, `failed_repeat` or `first_unequal` of the child). `numbers` holds the numbers of that item. |

## Check names

`<ep>` is the label of the EP on one GPU: `<key>@<device>`, for example `cuda@10de-2484-0`, the EP key,
and the device key of the GPU with no `gpu:` and with `-` for `:`. It is `<key>` alone for an EP with no GPU
to run on. The label has no `:`. The EP check is `<ep>:pair`. A report of the format 1.10.0 or earlier names it `<ep>`
with no `:` ([ADR-C15Y](../decisions/entries/C15Y-certify-format-1-11-0-tree-rule-and-pair-check.md)).
`details.eps.<ep>.device` gives the device key.

| Check | Meaning |
|---|---|
| `cpu:video`, `cpu:live` | The CPU reference, one time for the run, in one child process: the pipeline on the CPU EP on the 30 test frames of the package in the running mode `video`, then in the running mode `live`. `cpu:video` passes when each frame has a person. `cpu:live` passes when its outputs are finite. They run first, at the two levels. The CPU EP has no EP check. |
| `<ep>:probe` | The L3 probe of the EP (`verify()`) on the GPU, in a child process. It fails when `max_abs_diff` is more than `details.thresholds.probe_max_abs_diff` of the EP. |
| `<ep>:video` | The pipeline on the EP on the test frames in the running mode `video`, in a child process. Frame 0 is compared with frame 0 of `cpu:video` with each threshold. A later frame fails only on `people-differ`, `not-finite` or `box-differs`. The first frame that fails gives the reason. `numbers` holds the numbers of frame 0 with no `people_cpu`, or of the first frame that failed (`facts.failed_index`) with its `people_cpu`, and `later_keypoint_box_fraction_max`: the worst keypoint difference of the later frames, a record only. A failure `partial-placement` adds `cpu_nodes`. |
| `<ep>:live` | The pipeline on the EP on the test frames in the running mode `live`, in a child process. It passes when each frame has finite outputs and a person. A failure `not-finite` or `no-person` writes `facts.failed_index`. |
| `<ep>:jpeg-decode`, `<ep>:jpeg-preprocess` | Only on `cuda` and `trt-rtx`: the two quick checks of the GPU frame path (`run_jpeg_quick_checks()` of `core/decode/certification.py`), in one child process. They never change `<ep>:pair`. |
| `<ep>:pair` | The roll-up check of the EP on one GPU: it runs no test. It passes only when `<ep>:probe`, `<ep>:video` and `<ep>:live` pass. Else it has the result and the reason of the first of them that failed, or else of the first that did not run. |
| `<ep>:probe:exit`, `<ep>:video:exit`, `<ep>:live:exit`, `cpu:live:exit`, `mediapipe:smoke:exit` | The check `exit` of the contract for a child that gave its result and did not end cleanly. |
| `<ep>:pipeline-1`, `<ep>:pipeline-3`, `<ep>:pipeline-6` | Level `full`: the timing of the pipeline on the EP at 1, 3 and 6 cameras, each in a child process. It is `record-only`, and `numbers` holds the times, the peak VRAM of the child (null on the CPU EP and with no reading), `seconds`, and on a pair `against_cpu`. A run that raises is `not-run` with the exception class. |
| `<ep>:jpeg` | Level `full`: the outcome of the JPEG certification (`run_jpeg_certification()` of `core/decode/certification.py`) on the EP, in one child process. It is `fail` when a check failed, else `pass` when a check passed. It never changes `<ep>:pair`. |
| `<ep>:jpeg:<name>` | Level `full`: one check of the JPEG certification that the EP can have, with the name, the result, the reason code and the numbers of that check. [Checks of the JPEG certification](#checks-of-the-jpeg-certification) gives the labels of each name. |
| `cpu:pipeline-<n>`, `cpu:jpeg`, `cpu:jpeg:<name>` | Level `full`: the same checks of the CPU EP. They run after `cpu:video` and `cpu:live`, and before the checks of each EP. |
| `mediapipe:smoke` | Level `quick` with the default selection only: the pipeline `mediapipe-holistic-tasks@skellytracker` on the 30 test frames in the running mode `live`, in a child process, after each EP check. It runs only when no row of the list `mediapipe` of `ep_evidence.yaml` records a pass for this MediaPipe version, Python version and OS key. It passes when each frame has a present row with finite values. Its `module` is `MediaPipe`. It is not an EP check: it stores nothing. Its summary item has the group `component`, the name `MediaPipe` and the result of the check. A check that is `not-run` has no summary item. The one exception: with no MediaPipe installed, the item is `skipped` with `not-installed`. |
| cleanup `field-test-opt-in` | The removal of the opt-in that a check that did not pass wrote. |

## Checks of the JPEG certification

`core/eps/certify_checks.yaml` is the list of the check names of this package (section 5.7 of the contract). It
gives each check with its level, its rule, its numbers with their units and its labels. A test checks that this
table agrees with the list. The name of a row of the report is `<label>:jpeg:<name>`, for example
`cuda@10de-2484-0:jpeg:gpu_decode.baseline_420`. `Runs on` gives the EP keys of the labels that have the row. The
label `cpu` is the CPU EP. A label has no row of a check that its EP can never have (rule 1 of section 5.8 of the
contract). A check of the CPU paths only is under the label `cpu` only, one time for the run (rule 2).
`judged` means a pass rule: `pass` or `fail`. The YAML list gives the rule.
"Judged only with a reviewed row" means: the check is judged only on a GPU model with a reviewed pass row of
`ep_evidence.yaml` for the EP and the OS ([ADR-8N03](../decisions/entries/8N03-certify-report-rules-of-format-1-10.md) item 8).
On a GPU model with no such row, the check is `record-only`, also for an exception.
`preprocess_graph_amd_ep.frame_upload` and `preprocess_graph_amd_ep.output_binding_forms` run only on a dedicated GPU
(`DEDICATED_ONLY`, rule 8 of section 5.8 of the contract). A `directml` label whose GPU has `GpuInfo.is_integrated` true (DXCore
`IsIntegrated` on Windows) has no row of them. With false or null (not known), the label has the rows.

| Check | Runs on | Result |
|---|---|---|
| `cpu_decode.baseline_420` | `cpu` | judged |
| `cpu_decode.baseline_422` | `cpu` | judged |
| `cpu_decode.baseline_444` | `cpu` | judged |
| `cpu_decode.progressive` | `cpu` | judged |
| `cpu_decode.grayscale` | `cpu` | judged |
| `cpu_decode.no_dht` | `cpu` | judged |
| `cpu_decode.rotation_90` | `cpu` | judged |
| `cpu_decode.rotation_180` | `cpu` | judged |
| `cpu_decode.rotation_270` | `cpu` | judged |
| `cpu_decode.size_320x240` | `cpu` | judged |
| `cpu_decode.size_640x480` | `cpu` | judged |
| `cpu_decode.size_1280x720` | `cpu` | judged |
| `cpu_decode.size_1920x1080` | `cpu` | judged |
| `cpu_decode.size_720x1280` | `cpu` | judged |
| `cpu_decode.truncated` | `cpu` | record-only |
| `gpu_decode.baseline_420` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.baseline_422` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.baseline_444` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.progressive` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.grayscale` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.rotation_0` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.rotation_90` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.rotation_180` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.rotation_270` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.size_320x240` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.size_640x480` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.size_1280x720` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.size_1920x1080` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.size_720x1280` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.batch_1` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.batch_3` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.batch_6` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.no_dht_refused` | `cuda`, `trt-rtx` | judged |
| `gpu_decode.truncated_420` | `cuda`, `trt-rtx` | record-only |
| `gpu_decode.truncated_422` | `cuda`, `trt-rtx` | record-only |
| `preprocess_graph_ep.yolox_person` | `cuda`, `trt-rtx` | judged |
| `preprocess_graph_ep.yolox_person_mixed_sizes` | `cuda`, `trt-rtx` | judged |
| `preprocess_graph_ep.rtmw_wholebody133` | `cuda`, `trt-rtx` | judged |
| `preprocess_graph_ep.rtmw_wholebody133_mixed_sizes` | `cuda`, `trt-rtx` | judged |
| `preprocess_graph_ep.node_placement` | `cuda`, `trt-rtx` | record-only |
| `preprocess_graph_ep.device_handover` | `cuda`, `trt-rtx` | judged |
| `pipeline.gpu_auto_vs_cpu` | `cuda`, `trt-rtx` | record-only |
| `pipeline.repeat_equal` | `cpu`, `cuda`, `trt-rtx`, `directml`, `amdgpu`, `migraphx` | judged |
| `preprocess_graph_amd_ep.yolox_person` | `directml`, `amdgpu`, `migraphx` | judged only with a reviewed row, else record-only |
| `preprocess_graph_amd_ep.yolox_person_mixed_sizes` | `directml`, `amdgpu`, `migraphx` | judged only with a reviewed row, else record-only |
| `preprocess_graph_amd_ep.rtmw_wholebody133` | `directml`, `amdgpu`, `migraphx` | judged only with a reviewed row, else record-only |
| `preprocess_graph_amd_ep.rtmw_wholebody133_mixed_sizes` | `directml`, `amdgpu`, `migraphx` | judged only with a reviewed row, else record-only |
| `preprocess_graph_amd_ep.rtmw_wholebody133_far_corner_roi` | `directml`, `amdgpu`, `migraphx` | judged only with a reviewed row, else record-only |
| `preprocess_graph_amd_ep.node_placement` | `directml`, `amdgpu`, `migraphx` | record-only |
| `preprocess_graph_amd_ep.frame_upload` | `directml`, `amdgpu`, `migraphx` | record-only |
| `preprocess_graph_amd_ep.device_handover` | `directml`, `amdgpu`, `migraphx` | judged only with a reviewed row, else record-only |
| `preprocess_graph_amd_ep.output_binding_forms` | `directml`, `amdgpu`, `migraphx` | record-only |
| `preprocess_graph_amd_ep.device_mapping` | `directml`, `amdgpu`, `migraphx` | record-only |
| `pipeline_amd_ep.gpu_preprocess_no_frame_warning` | `directml`, `amdgpu`, `migraphx` | judged only with a reviewed row, else record-only |
| `pipeline_amd_ep.gpu_vs_cpu_preprocess` | `directml`, `amdgpu`, `migraphx` | record-only |
| `pipeline_amd_ep.auto_cpu_preprocess_no_warning` | `directml`, `amdgpu`, `migraphx` | judged only with a reviewed row, else record-only |
| `pipeline_amd_ep.repeat_equal` | `directml`, `amdgpu`, `migraphx` | judged only with a reviewed row, else record-only |

## Reason codes of the JPEG certification

The tuple `REASONS` of `core/decode/certification.py` holds these codes, with `_` in place of `-`: the report writes `-`, because a
reason code of the format 1.13.0 has no `_`. They are the reasons of the rows
`<label>:jpeg:<name>`, `<label>:jpeg`, `<label>:jpeg-decode` and `<label>:jpeg-preprocess`.

| Code | Meaning |
|---|---|
| `ok` | The check passed. On a `record-only` row: the pass rule of the check holds, and the result does not count on this hardware. |
| `over-limit` | A difference is more than the limit of the check. |
| `mismatch` | A shape, a dtype or a bitwise comparison is not equal. |
| `refused` | The GPU decoder refused a buffer that it must decode. |
| `not-refused` | The decoder decoded a buffer that it must refuse. |
| `warning-given` | The pipeline run gave a warning that the check does not allow. |
| `decoder-not-opened` | The GPU JPEG decoder is installed, but it did not open. |
| `ep-not-present` | The EP of the label can have the check, but the EP did not open: it is not installed, or it cannot use the GPU. |
| `no-gpu-decode-on-ep` | A `gpu_decode` check on an EP with no GPU JPEG decode. `certify()` never writes it, because a label of such an EP has no `gpu_decode` row. `run_jpeg_certification()` with no `names` gives it. |
| `component-not-installed` | The GPU JPEG decoder component of the EP is not installed. |
| `sidecar-not-available` | A package sidecar does not load. |
| `models-not-available` | The ONNX files of the built-in pipeline are not on this system. |
| `raised` | The check raised an exception. The fact `error` holds its class name. |
| `recorded` | A record-only check recorded its numbers. |

## The certify suite

The certify suite `skellytracker/tests/certify_suite/certify_platform.py` writes one report file with one module report. That module
report is the report of `certify("full")` of its section 4, with the checks of the suite first. The
sections have these slugs: `checkout` (1), `hardware` (2), `packs` (3) and `full` (4).

### Check names of the suite

Each check name of the suite holds a `:`. Thus it is never the check of an EP on a GPU. The suite
changes each character that a check name cannot hold to `-`.

| Check | Meaning |
|---|---|
| `suite:<slug>` | The result of a section, with the reason code of the section. `numbers` holds `seconds` of the child process of the section. Its `exit_code` is in `numbers`, or in `facts` when the section failed. Section 4 gives `suite:full` only when it gave no module report. |
| `suite:<slug>:<name>` | One check of a section, with its reason code. `numbers` holds its other number fields. |
| `suite:checkout:checkout`, `suite:checkout:python`, `suite:checkout:packages`, `suite:checkout:onnx-stack`, `suite:checkout:telemetry-switch` | Section 1: the git checkout, the Python version and the packages against `uv.lock`, the ONNX Runtime stack, and `ORT_DISABLE_TELEMETRY`. |
| `suite:hardware:probe-host`, `suite:hardware:eps-state`, `suite:hardware:<method>` | Section 2: `probe_host()`, `eps.status()` with `eps.recommend()`, and each OS tool, for example `nvidia-smi` or `cim-video-controller`. |
| `suite:packs:<key>`, `suite:packs:<ep>` | Section 3: the install and the probe of an EP. An EP that runs on one GPU has one check for each GPU, for example `suite:packs:directml@10de-2484-0`. `<ep>` is the label of the EP on that GPU in `certify()`. |
| `suite:packs:remove-<package>` | Section 3: the removal of a Windows ML package that the suite installed. A package with no known name gives `remove-<key>`. |
| `suite:<slug>:exit` | The check `exit` of the contract for a section child that gave its result and did not end cleanly. |
| cleanup `remove-windows-packages`, `remove-listed-file`, `delete-work-folder` | The removal of the Windows ML packages, the delete of a downloaded model file, and the delete of the work folder `.certify-work/`. |

### Codes of the certify suite

| Code | Where | Meaning |
|---|---|---|
| `bad-output` | check `suite:<slug>` | The child process of the section gave output that is not a result. |
| `crashed`, `timed-out` | check `suite:<slug>`, `suite:<slug>:exit` | The child process of the section ended with no result, or ran longer than its time limit. On `exit`, the child gave its result first. |
| `hung-at-exit` | check `suite:<slug>:exit` | The child process of the section did not end 20 seconds after its result. The suite stopped it. |
| `not-selected` | check `suite:<slug>` | The option `--only` did not select the section. |
| `cancelled` | check `suite:<slug>`, `evidence.reasons` | The person stopped the run with Ctrl+C, SIGTERM, SIGHUP or SIGBREAK. |
| `unspecified` | check | A `fail` or a `not-run` that has no reason code. |
| `no-isolated-store` | check `suite:packs`, `suite:full` | The isolated EP store of the work folder is not set. The section does not run. |
| `differences-flagged` | check `suite:hardware` | A value of skellytracker differs from the value of an OS tool. The section only records it. |
| `no-git` | check `suite:checkout:checkout` | Git is not on the host or the folder is not a git checkout. It is a fact, not an evidence rule. The suite reads no git tag ([ADR-HEW2](../decisions/entries/HEW2-no-certification-tag-in-the-certify-suite.md)). |
| `modified-tree` | check `suite:checkout:checkout`, `evidence.reasons` | The tree rule of the package (`certify-tree-rule.toml`) finds a change of code that the commit does not hold, or the commit has no valid rule file. The rule allows the work folder of the suite. |
| `python-mismatch` | check `suite:checkout:python` | The Python version is not in `requires-python` of `uv.lock`. |
| `packages-differ` | check `suite:checkout:packages`, `evidence.reasons` | An installed package has a version that differs from `uv.lock`, or a required package is missing. |
| `no-lock` | check `suite:checkout:python`, `suite:checkout:packages` | The checkout has no `uv.lock`. |
| `telemetry-on` | check `suite:checkout:telemetry-switch` | `ORT_DISABLE_TELEMETRY` is not `1` or `true`. The check is `record-only`. |
| `tool-missing`, `tool-failed`, `parse-failed` | check `suite:hardware:<method>` | The OS tool or file is absent, the tool exited with an error, or its output did not parse. |
| `not-offered` | check `suite:packs:<key>` | The Windows ML catalog does not offer the AMD EP for this system. |
| `catalog-raised` | check `suite:packs:<key>` | The Windows ML catalog raised an exception. The fact `error` holds its class name. |
| `install-<code>` | check `suite:packs:<key>` | The install of the pack failed with this code of `eps.install()`, for example `install-offline`. |
| a state code of the EP | check `suite:packs:<key>` | The host cannot use the EP, for example `os`, `vendor` or `cc`. |
| a code of `windows_ml.remove_installed()` | check `suite:packs:remove-<package>` | The Windows ML package did not go, for example `package-not-removed`, `package-in-use`, `package-unknown` or `record-refused`. `package-in-use`: Windows refused the removal with HRESULT 0x80073D02, because a running process uses the package, for example the process of the install. Close that application, then run the removal again. |
| `cleanup-raised` | check `suite:packs:remove-<key>` | The removal of the Windows ML packages raised an exception. The fact `error` holds its class name. |
| `outside-model-root` | cleanup `remove-listed-file` | A file of the remove list is not inside `skellytracker/core/model_zoo/`. The suite does not delete it. |
| `not-deleted` | cleanup `delete-work-folder` | The work folder `.certify-work/` did not go. Delete it by hand. |
| `section-1-not-run` | `evidence.reasons` | Section 1 gave no facts of the checkout. |
| `no-commit` | `evidence.reasons` | Section 1 found no commit, or the package does not know its commit. |
| `python-differs` | `evidence.reasons` | The check `suite:checkout:python` failed. |
| `partial-run` | `evidence.reasons` | A section was not selected, did not run, or gave no result. |

A section and a check of the suite can also hold a code of the list above, for example `probe-l3-failed`,
and the bare class name of an exception.
