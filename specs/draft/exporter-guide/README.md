# Exporter guide (draft)

**Status: DRAFT. This guide is not complete. Phase 3 (accuracy reports and benchmarks) is not a
part of this guide yet.**

This guide tells an agent how to build an exporter, or how to build one again from an empty branch.
An exporter is a repository that exports one or more model families of an upstream library to ONNX,
writes the sidecar of each family, proves parity with the upstream library, and gives the result to
skellytracker as a bundle. A sidecar is one YAML file that describes the runtime contract of one
model family ([sidecar spec](../../model-sidecar/README.md)).

Read this file first. It is the only entry point. You need no other context: each page tells what
it is for, when to read it, its steps, its inputs, its outputs and its stop points.

## Status and owner

- A local plan of the user owns the creation of this guide. Git does not track that plan. Do not
  ask for it, and do not use a different draft as a rule. If this guide does not tell you what to
  do, stop and ask the user.
- The guide stays in `specs/draft/exporter-guide/` until a real exporter rebuild has passed with
  it ([ADR-x64y](../../../decisions/entries/x64y-draft-exporter-guide-folder.md) item 5). Then it
  moves to the repository `skellyspecs`
  ([ADR-2DJ8](../../../decisions/entries/2DJ8-spec-tools-with-no-package-import.md) item 1;
  [After the move](#after-the-move)). The first test run is the rebuild of OpenMMLab-Exporter
  ([OpenMMLab test run](libraries/openmmlab-test-run.md)).
- The work of this guide ends at the hand-over and the acceptance gate of skellytracker.

## What applies now

- Each page of this guide applies now. A page that is not written has no rule here yet. Phase 3 is
  such a part.
- [`sidecars/README.md`](sidecars/README.md) gives what is normative in the sidecar part.
- If a page of this guide and a file of the
  [model addition workflow](../../model-sidecar/model-addition-workflow/README.md) do not agree,
  the workflow is correct, except where a page names a user ruling that replaces a workflow line
  ([known open items](sidecars/known-open-items.md#open-items-of-this-guide)). Tell the user about
  each other disagreement.
- The skellytracker 2.0.0 pre-release is not published today
  ([stage 1.11](../../sidecar-implementation-plan.md#111-checkpoint-the-200-pre-release)). Until
  it is published, your exporter uses the package of the checkout
  ([Run the skellytracker tools](sidecars/README.md#run-the-skellytracker-tools)).
- Each environment runs Python 3.13.18. No older Python is allowed, also not in a container
  ([ADR-0GHT](../../../decisions/entries/0GHT-python-3-13-in-each-environment.md)).

## Read order

1. This file.
2. [Role, sources and limits](guide/role-and-limits.md).
3. [The phases](phases/README.md).
4. The page of your current phase. It names each other page that a step needs.

## The phases

| Phase | Page | Ends at |
|---|---|---|
| 1. Bootstrap | [Phase 1: bootstrap](phases/phase-1-bootstrap.md) | Gate 1: the repository, the agent files, the decision log and the toolchain pass their checks. |
| 2a. Export | [Phase 2: export](phases/phase-2-export.md) | The final ONNX files, after the graph review of the user. |
| 2b. Sidecar and hand-over | [Phase 2: sidecar and hand-over](phases/phase-2-sidecar-and-hand-over.md) | The end gate: each bundle has a final response of the skellytracker session. |
| 3. Accuracy and benchmarks | not written | Not a part of this guide yet. |

## Files

| File | Content |
|---|---|
| [`guide/role-and-limits.md`](guide/role-and-limits.md) | Your role, the sources and their order, the hard limits, the stop points, unknown facts |
| [`guide/repository-layout.md`](guide/repository-layout.md) | The folders of an exporter and the boundary to skellytracker |
| [`guide/final-report.md`](guide/final-report.md) | The report to the user at the end of each phase |
| [`guide/acceptance.md`](guide/acceptance.md) | The "Done when" items of each phase, as an index |
| [`phases/`](phases/README.md) | The phases, their steps and their gates |
| [`features/`](features/environment.md) | One page for each feature: [environment](features/environment.md), [export chain](features/export-chain.md), [graph review](features/graph-review.md), [sidecars](features/sidecars.md), [agent files and decision log](features/agent-files-and-decision-log.md) |
| [`scaffold/`](scaffold/kit-values.md) | Files to copy into the exporter: [kit values](scaffold/kit-values.md), [project rules](scaffold/agents-md-project-rules.md), [`.gitignore` lines](scaffold/gitignore-additions.txt), [`pyproject.toml`](scaffold/pyproject.phase1.toml), [graph review template](scaffold/graph-review-template.md) |
| [`libraries/`](libraries/openmmlab.md) | Facts of one upstream library: [OpenMMLab](libraries/openmmlab.md), and its [test run](libraries/openmmlab-test-run.md) |
| [`sidecars/README.md`](sidecars/README.md) | The sidecar part: how to use it, the block for the exporter `AGENTS.md`, the "Sidecars" section and the dependency on skellytracker |
| [`sidecars/where-to-read.md`](sidecars/where-to-read.md) | The steps that check the skellytracker checkout and its branch |
| [`sidecars/known-open-items.md`](sidecars/known-open-items.md) | The known open items: what an existing exporter owes, and the open items of this guide |

## Add a model or request a spec change

To add a model, or to request a change to the sidecar spec, follow the
[model addition workflow](../../model-sidecar/model-addition-workflow/README.md). It is the same
process for an exporter agent, a human contributor and a skellytracker session. It holds the rules
for the sidecar files, the validation, the publishing, parity and the hand-over. This guide does not
repeat them. It gives the order of the steps and links each rule.

To add a pipeline file, or to change a node type of the pipeline spec, follow
[Pipeline contributions](../../pipeline/contributions.md).

## Paths

- The skellytracker checkout must be in `../freemocap/skellytracker` from the root of your repo,
  on the branch `dom/sidecars-pipelines-jpegs`
  ([Where to read the spec](sidecars/where-to-read.md#where-to-read-the-spec)).
- Read this guide in that checkout:
  `../freemocap/skellytracker/specs/draft/exporter-guide/`. Read its files as normal files. Then
  the relative links resolve.
- Do not change a file of the checkout. The only exception: the new version folders of your own
  bundles in `intakes/` ([Hand-over bundles](../../model-sidecar/model-addition-workflow/hand-over.md)).
- The folder `specs/exporter-guide/` does not exist. No stub stays at an old path of this guide.

### After the move

The sidecar spec, the pipeline spec and this guide move to the repository `skellyspecs`
([ADR-2DJ8](../../../decisions/entries/2DJ8-spec-tools-with-no-package-import.md) item 1). The
move has not started. Read each file at its path today. After the move, the same files are in these
folders of `skellyspecs`:

| Path today, in the skellytracker checkout | Path after the move, in `skellyspecs` |
|---|---|
| `specs/model-sidecar/` | `model-sidecars/` |
| `specs/pipeline/` | `tracker-pipelines/` |
| `specs/draft/exporter-guide/` | `exporter-guide/` |

- The tools that check the specs move with them. `tools/intake_bundle.py` moves.
  `tools/intake_gate.py` stays in skellytracker.
- `intakes/` stays in skellytracker.
- skellytracker then reads the specs from a sibling checkout `skellyspecs`. When the paths change,
  this guide in its new folder tells you which checkout to read.
