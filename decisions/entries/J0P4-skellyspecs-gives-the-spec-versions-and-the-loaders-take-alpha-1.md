# J0P4 — skellyspecs gives the spec versions, and the loaders take `2.0.0-alpha.1`

**Status:** accepted, 2026-12-14 (user; PR: pending). It stays `accepted`: no absorb document states item 2.

## Decision

This entry supersedes [ADR-6GE2](6GE2-spec-version-follows-skellytracker.md) in full.

1. **The owner of the versions.** skellyspecs ADR-YA05 replaces ADR-6GE2 for the versions of the
   sidecar spec and the pipeline spec. A spec version does not follow the version of skellytracker.
   These headings state the rules, also the rules of ADR-6GE2 that stay:
   - [Behaviour](../../../skellyspecs/model-sidecars/format/versioning.md#behaviour),
     [Semantics](../../../skellyspecs/model-sidecars/format/versioning.md#semantics),
     [Validation rules](../../../skellyspecs/model-sidecars/format/versioning.md#validation-rules) and
     [Authoring guidance](../../../skellyspecs/model-sidecars/format/versioning.md#authoring-guidance)
     of the versioning section;
   - [Revisions](../../../skellyspecs/model-sidecars/changelog.md#revisions) of the sidecar changelog and
     [Revisions](../../../skellyspecs/tracker-pipelines/changelog.md#revisions) of the pipeline changelog.
2. **The loaders.** The sidecar loader and the pipeline loader load `"2.0.0-alpha.1"`. They also load
   `"2.0.0"` until each reference example, each package sidecar and each built-in pipeline has the new
   value. This is a temporary difference from `V-format.versioning-1` and `V-pipeline.file-1`: these
   rules refuse `"2.0.0"` until its release.

## Reason

- The user decided skellyspecs ADR-YA05 on 2026-12-11.
- The reference examples of `skellyspecs` still have `"2.0.0"`. They wait for a re-export. A loader
  that refuses `"2.0.0"` now loads no reference example and no built-in pipeline.
- A pre-release changes no rule of the text that a loader reads, so the two values have one reading.

## Open work

[open-work.md](../open-work.md)
