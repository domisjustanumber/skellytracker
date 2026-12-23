# ST6J — The conformance suites of skellyspecs run through an adapter

**Status:** proposed, 2026-12-23 (the user approved the direction; an agent chose the details). It
carries out skellyspecs ADR-GWF3, which is also proposed.

## Decision

1. **The suites.** `skellytracker/tests/test_skellyspecs.py` runs the suites `model-sidecars`,
   `tracker-pipelines` and `certify-reports` of `skellyspecs` on the package, at the pinned commit.
   The [implementer guide](../../../skellyspecs/implementer-guide.md) gives the process.
2. **The pin moves** from `[skellyspecs_pin]` of `kit.toml` to `[tool.skellyspecs]` of
   `pyproject.toml`. This changes the place in item 1 of
   [ADR-S008](S008-specs-pin-and-links-to-skellyspecs.md). The rest of that item stays:
   `tools/skellyspecs_pin.py` checks and clones the sibling checkout. `[[tool.skellyspecs.format]]` there
   declares the versions of the sidecars, the pipelines, the certify report and the template file.
3. **The adapters.** `skellytracker/tests/spec/spec_adapter.py` holds one runner for each spec section.
   `spec_adapter_old_resize.py` runs the old resize functions, as the suite
   `model-sidecars-old-resize`. It goes with those functions.
4. **The expected results** are in `spec_expected.toml` and `spec_expected_old_resize.toml`. They
   replace the test of the `verified_against` entries.
5. **No new import.** No new file imports Python code of `skellyspecs`, and `conftest.py` puts no
   folder of it on `sys.path`. Five files still do, through `use_spec_tools()`:
   `intake_gate.py`, `sidecar_trace_package.py`, `test_intake_gate.py`,
   `test_package_traceability.py` and `test_package_sidecar_trace.py`. This keeps the part of
   [ADR-2DJ8](2DJ8-spec-tools-with-no-package-import.md) for these tools.
6. Five test files are deleted, because the suites hold their checks: `test_package_vectors.py`,
   `test_package_examples.py`, `test_landmark_schemas.py`, `test_pipeline_package_schema.py` and
   `test_package_verified_against.py`. The check for a placeholder hash in a package file stays, in
   `test_no_placeholder_hash.py`.
7. **The sidecar version.** The loader takes `2.0.0-alpha.1`, the version of `formats.toml`
   (skellyspecs ADR-YA05), and also `2.0.0`, as the pipeline loader does. This replaces
   [ADR-6GE2](6GE2-spec-version-follows-skellytracker.md) for the version that the loader takes.
8. **The certify report.** `certify_reports()` of the adapter gives two reports of `certify("quick")` on the
   fake host of `tests/test_certify.py`: one that passes and one whose probe crashes. The suite checks each
   rule of the report format. `problems_of()` of `tests/test_certify.py` stays: it also checks the names
   of this package.

## Reason

- The tests imported the tools and the private test helpers of `skellyspecs`. A rename there broke
  the tests here.
- Each repository that implements a spec now runs the same tests.

## Consequences

- A test run gives one result for each suite, not one for each vector case. The failure text names
  each case.
- A spec change needs a new pin before the suites see it.

## Evidence

At `bfa18c86` with this change, Windows, Python 3.13.18: `model-sidecars` 333 pass and 24 skip,
`model-sidecars-old-resize` 30 pass, 4 fail and 41 skip, `tracker-pipelines` 150 pass,
`certify-reports` 1 pass. Each skip and each failure has a row. The 12 numeric cases of
`pre.resize.stretch` ran on the package for the first time, and all passed.
At `42bb996d` with skellyspecs `5112d65a`, `certify-reports` has 2 pass.

## Open work

- Change the five files of item 5 to commands of the spec tools.
- The package sidecars have `2.0.0-alpha.1` since OpenMMLab-Exporter 1.1.1-alpha.1, and the pipelines pin
  their hashes. The loaders stop to take `2.0.0` until its release, after the model sources on Hugging
  Face have no sidecar with `2.0.0`.
