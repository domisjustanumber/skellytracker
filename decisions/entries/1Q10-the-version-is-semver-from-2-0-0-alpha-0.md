# 1Q10 — The version of skellytracker is SemVer, from 2.0.0-alpha.0

**Status:** accepted, 2026-12-14 (user; PR: pending). It stays `accepted`: no absorb document states item 3 and item 4.

## Decision

1. **The version.** `__version__` of `skellytracker/__init__.py` is SemVer with no `v`:
   `2.0.0-alpha.0`. The bumpver pattern of `pyproject.toml` is `MAJOR.MINOR.PATCH[-TAG.NUM]`.
   bumpver makes no commit, no tag and no push.
2. **No release.** This change makes no tag and publishes nothing.
3. **The old sidecar loader.** `core/sidecar/loader.py` compares `schema_version` with the fixed value
   `v2024.09.1019`, the last CalVer value of `__version__`. It does not read `__version__`.
4. **The report of `certify()`.** `package.version` is `skellytracker.__version__`, not the version of
   the installed metadata.
5. **The versions unit of the kit.** This repository takes it, with the exception of the workflow
   `versions.yml` ([Versions and releases](../../AGENTS.md#versions-and-releases)). `code_paths` is
   `skellytracker/`. towncrier runs with `uvx` at a pinned version, not from the dev group.

## Reason

- The next release is the 2.0.0 pre-release of stage 1.11 of the
  [implementation plan](../../specs/sidecar-implementation-plan.md#111-checkpoint-the-200-pre-release).
- The old loader reads only CalVer. With `2.0.0-alpha.0` as the installed version, it refused each of
  the five old package sidecars.
- The build normalises `2.0.0-alpha.0` to the PEP 440 form `2.0.0a0` in the metadata. The certify
  contract needs the SemVer form, so `certify()` gave the evidence reason `no-version`.

## Evidence

2026-12-14, one run each, Windows 11, Python 3.13:

- `load_sidecar` with the installed version set to `2.0.0-alpha.0` in memory: `SidecarSchemaVersionError`
  for `rtmpose-body`, `rtmpose-face`, `rtmpose-hand`, `rtmw-wholebody` and `yolox`. With
  `v2024.09.1019`, all five load.
- `normalise_version("2.0.0-alpha.0")` of flit-core gives `2.0.0a0`.

## Alternatives rejected

- Start at `2.0.0`: it names the final release before the pre-release.
- Change the `schema_version` of the old sidecars: stage 2 of the plan deletes them.
