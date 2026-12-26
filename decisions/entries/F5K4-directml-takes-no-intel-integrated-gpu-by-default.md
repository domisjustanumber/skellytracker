# F5K4 — DirectML takes no Intel integrated GPU unless a caller names it

**Status:** accepted, 2026-12-26 (user).

This entry changes item 5 of [ADR-Z5X7](Z5X7-field-test-state-and-directml.md) (consolidated in
[ADR-6A1Y](6A1Y-field-test-and-amd-eps-consolidation.md)): `directml` no longer uses each GPU of the host.

The user, 2026-12-26: "we've already ruled out we never want to run DirectML on an iGPU on Intel. [...] There may also
be newer generations of the Intel Intel integrated GPU that works better, like the Core 7 series rather than the i7,
etc. So those series may work with DirectML. Again, probably with FP32, maybe with FP16 we'll need to test."

## Decision

1. The row of `directml` in `ep_catalog.yaml` has `default_exclusions`: a list of rules with `vendor`,
   `is_integrated` and `reason`. Its one rule matches an Intel GPU whose `is_integrated` is true.
2. A GPU that a rule matches is a GPU of the EP only for a caller that names its device key. With no device key, it
   is not in `run_devices()`, it is not the default GPU of `build_session()` or of `verify()`, it has no
   `DeviceCheck` and no `RunDevice` in `status()`, and it is not a GPU of the default precision.
3. When each GPU that could run the EP matches a rule, the EP has the state `unsupported` with the reason code
   `no-device`. Its reason is the `reason` of the rule.
4. A device key still names such a GPU: `run_devices()`, `check_start()`, `build_session()`, `verify()`,
   `clear_local_failure()` and a pipeline run with `device` take it. This is how a newer Intel chip gets its test.
5. A GPU whose `is_integrated` is not known (None) matches no rule. An AMD GPU and an Intel GPU that is not
   integrated do not change: the user did not decide on AMD integrated GPUs.
6. The rule is in one place: `ep_gpus()` of `core/eps/targets.py`, with `EpCatalog.default_exclusion()`.

## Reason

With no device, a run divides its cameras between the GPUs of `run_devices()`. On a PC with an RTX 3070 and an Intel
UHD Graphics 770, `run_devices("directml")` gave the two GPUs, so a run could put cameras on the Intel chip. The
fp32 files of RTMW x-384 and RTMPose m-256 gave wrong results there for the second and the third person of each batch
of 3 ([ADR-FZ7Y](FZ7Y-fp32-default-on-directml.md), Consequences). The L3 check of `verify()` cannot see this fault:
its probe model has a batch of 1.

## Consequences

- On a PC whose only GPU is an Intel integrated GPU, `directml` is not usable in `status()`, and a run on it with no
  device raises `EpUnavailableError` with the reason of the rule.
- An application that lists the GPUs of `directml` from `status()` does not show an Intel integrated GPU. The device
  keys of each GPU of the host come from `gpu_device_keys()` and from `skellytracker-eps status`.
- A named Intel integrated GPU has no `DeviceCheck` in `status()`, so `choose_execution_provider()` gives no stop
  message for it. The start check of the run still applies the check rule to it.
- Only the Intel UHD Graphics 770 is measured. The rule also bars each other Intel integrated GPU, with no measurement.
- The catalog revision changes, so each stored L3 verdict has an other key.

## Evidence

OpenMMLab-Exporter ADR-A3GM (commit `bc7edf3`). Tests: `skellytracker/tests/test_eps_targets.py`, with a host that
has only an Intel integrated GPU, a host with an NVIDIA GPU beside it, the Intel GPU named by its key, and a GPU whose
`is_integrated` is not known.

## Alternatives rejected

- A name of the vendor in the code. A catalog field beside `precision_exclusions` keeps the rule with the other
  facts of the EP, and a later measurement of a newer chip changes only the catalog.
- No Intel integrated GPU at all, also with a device key. A newer chip then has no way to its test.
- The same rule for AMD integrated GPUs. No such GPU is measured, and the user did not decide on them.
