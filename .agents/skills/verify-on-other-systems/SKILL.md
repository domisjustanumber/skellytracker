---
name: verify-on-other-systems
description: Other-system facts. Use it when a task needs a fact from another OS or from hardware that your system does not have, for example a codec, driver or camera check, before you propose a script, a probe or a manual step for a person, and before you add a script that names or guards for a system.
---

# Verify on other systems

## Steps

1. Name the check of `skellytracker.certify(level)` that gives the fact (`skellytracker/core/eps/certify_checks.yaml`). The self-test
   is the only way to another system: a script or a manual step for a person is not.
2. If no check gives the fact, add a check to the spec and to the self-test. Follow the sections
   "5.5 How a package adds a check" and "5.6 When a check can exist, and its level" of
   `certify-reports/report-format.md` of the skellyspecs repository. They also give the safety
   rules. Write the check name in `skellytracker/core/eps/certify_checks.yaml`, in the same commit as its script or before it.
3. Mark the fact `[NV]` (not verified) in the spec, and put it in
   [`open-work.md`](../../../decisions/open-work.md).
4. Tell the user which certify report will give the result.

## Reference

- A CI runner with no device can still run the checks that need no device, for example the portable
  tests. Use CI only for what it can check.
- A script outside the product code that names or guards for a system has the comment
  `script-purpose: <kind> ...` in one of its first 5 lines. Use one of these kinds:
  - `certify-check <name>`: the script serves this certify check. `<name>` is a check name as
    `skellytracker/core/eps/certify_checks.yaml` writes it, for example `<label>:usb3-trial`, or that name with each
    placeholder filled in, for example `cuda@10de-2484-0:usb3-trial`.
  - `local-study (<what>)`: a measurement on your own system. Its result is a fact about your
    system only. Mark it not verified for each other system.
  - `tool (<what>)`: the script builds, formats or checks files. It tests no product behaviour.
  - `ci (<workflow>)`: only the workflow `.github/workflows/<workflow>` runs it, with no device.
  The markers `certify-check: <name>` and `other-systems: not applicable (<reason>)` are not valid.
  `tools/check_other_systems.py` refuses each other script that names or guards for a system.
