# Repository Instructions

Exporter agents: start from [`exporter-guide/README.md`](../skellyspecs/exporter-guide/README.md) of the
sibling checkout `../skellyspecs`.
To add a model or to request a change to the sidecar spec, follow the
[model addition workflow](../skellyspecs/model-sidecars/model-addition-workflow/README.md).
It is the same for an exporter agent and for a human contributor.
Exporter agents must not change files in this repository, except the new version folders of their
own bundles in `intakes/`. They run `pack` and `list` of `tools/intake_bundle.py` of
`../skellyspecs` with Python 3.13 and `python -B`. They run `pack --dry-run` of the same tool, `batch`
of `skellytracker/tests/repo_tools/intake_gate.py` and `fill` of `tools/make_vectors.py` of `../skellyspecs` in the environment
of this checkout, with
`uv run --project ../freemocap/skellytracker --no-sync python -B`.
`fill` writes only the given vector file, in the payload folder of their own bundle. They run
`fill` before `pack`.
These commands write no other file here
([ADR-ZXD7](decisions/entries/ZXD7-bundle-process.md);
[ADR-JAA4](decisions/entries/JAA4-one-batch-field.md);
[ADR-8DSW](decisions/entries/8DSW-vector-files-are-the-case-source.md)).
`fill` runs the code of its reference folder. Exporter agents run `fill` only with the reference
folder of their own bundle. `fill` refuses a folder of this checkout and a folder that is not the
`reference/` folder of the payload of the vector file
([ADR-AD33](decisions/entries/AD33-bundles-are-untrusted-input.md)).

<!-- kit:writing-rules -->
All new and changed documentation must use ASD-STE100 Simplified Technical English.
This rule applies to `AGENTS.md`, skills, decision entries and templates.
Use short sentences. Use active voice. Use one instruction per sentence.
Use "must" for a requirement.
Keep technical names, field names, values, formulas, code and YAML unchanged.
The STE rule gives the words of a text. The skill `writing-for-agents` gives the structure of a text
for an agent. Use the two together.
The STE rule does not apply to an imported skill. Its text stays as its source wrote it.
<!-- /kit -->
In this repository, the STE rule also applies to each nested `AGENTS.md`, the model addition
workflow, the exporter guide and the sidecar spec. "Values" includes enum values.

This file holds the rules for each task. The other instructions load only when you need them
([ADR-GN3D](decisions/entries/GN3D-module-decision-logs.md)):

| Where | When it applies |
|---|---|
| [`skellytracker/AGENTS.md`](skellytracker/AGENTS.md) | Package code and tests: layout, detector registries, ONNX Runtime, code conventions, test notes |
| [`research/AGENTS.md`](research/AGENTS.md) | A research note, its sources and the research decision log |
| [`model-sidecars/AGENTS.md`](../skellyspecs/model-sidecars/AGENTS.md) of `../skellyspecs` | The sidecar spec, a sidecar or a reference example |
| [`tracker-pipelines/AGENTS.md`](../skellyspecs/tracker-pipelines/AGENTS.md) of `../skellyspecs` | The pipeline spec: the pipeline config format, its node types and its examples |
| [Skills](#2-skills) | One step of a task, for example a commit on the working branch |

The two spec files are in the sibling checkout `../skellyspecs`. They are not modules of this
repository.

A rule that applies to one folder goes in the `AGENTS.md` of that folder.
A folder with a nested `AGENTS.md` is a module.
When a rule moves out of this file, its heading stays here with a link to the new place
([ADR-2XW6](decisions/entries/2XW6-process-entries-consolidation.md)).
A procedure for one step of a task goes in a skill.
Each `CLAUDE.md` only imports its `AGENTS.md`: its full content is `@AGENTS.md`.
Do not put instructions in a `CLAUDE.md`.

## 1. Purpose

skellytracker is the tracking backend for freemocap. [`README.md`](README.md) gives the install
extras, the quick start and the API overview.
A detector that runs an ONNX model reads a sidecar: one YAML file that describes the runtime contract
of one model family. The spec starts at [`model-sidecars/README.md`](../skellyspecs/model-sidecars/README.md).
The exporter repositories make ONNX files and write their sidecars: OpenMMLab-Exporter,
Roboflow-Exporter, Ultralytics-Exporter and Qualcomm-Exporter.

The project is in its implementation stage from the rebuild at the gate of phase 0
([Stages](../skellyspecs/model-sidecars/model-addition-workflow/README.md#stages);
[ADR-V6G2](decisions/entries/V6G2-implementation-stage.md)).
The stages of phase 1 of the implementation plan implement the spec in the package code.
The spec can still change through a proposal.
A spec change must land before the stage of phase 1 that implements it. There is no spec freeze.

- The sidecar spec, the pipeline spec, the exporter guide and the spec tools are in the repository
  `skellyspecs`. This repository reads them in the sibling checkout `../skellyspecs`, at the commit
  of `[skellyspecs_pin]` in `kit.toml`. `tools/skellyspecs_pin.py` checks and clones that checkout.
  A spec change lands in `skellyspecs` first. Then the pin moves here
  ([ADR-2DJ8](decisions/entries/2DJ8-spec-tools-with-no-package-import.md);
  [ADR-S008](decisions/entries/S008-specs-pin-and-links-to-skellyspecs.md)).
- A spec tool of `skellyspecs` imports no `skellytracker`, no `onnx` and no `onnxruntime`, also in a
  function body. `tools/sidecar_refs.py` stays such a tool: the package gets no command that
  replaces it ([ADR-D3FF](decisions/entries/D3FF-sidecar-refs-stays-a-spec-tool.md)). The bundle tool of `skellyspecs` requires `--root`, and it names no path of the package. The parts
  that need the package stay here
  ([ADR-2DJ8](decisions/entries/2DJ8-spec-tools-with-no-package-import.md)). No file in `tools/`
  imports the package: a tool or a test that imports it is under `skellytracker/tests/`. The tests
  that check the package against the specs are in `skellytracker/tests/spec/`. The tools that
  import the package are in `skellytracker/tests/repo_tools/`, and the certify suite is in
  `skellytracker/tests/certify_suite/`. A moved tool leaves no wrapper file in `tools/`. A file under
  `skellytracker/tests/` can import a module of `tools/`: the rule has one direction only
  ([ADR-W7DC](decisions/entries/W7DC-no-file-in-tools-imports-the-package.md)):
  - `skellytracker/tests/repo_tools/intake_gate.py` holds `batch` and the load findings. Its `verify` is `verify` of the bundle
    tool plus the load findings. It gives the package sidecar root to the bundle tool.
  - `skellytracker/tests/repo_tools/sidecar_trace_package.py` gives the trace tool the sidecar resolver and the package root.
    Each command of the trace tool runs through it here.
  - `skellytracker/tests/spec/test_package_verified_against.py` checks that each `verified_against` entry of the
    form `skellytracker/<path>.py::<function>` names a function of the package. The vector tool
    checks only the form of such an entry.
  - The selector code has its lead copy in the spec, `model-sidecars/reference/sidecar_normalize.py`.
    The package keeps its copy `skellytracker/core/model_spec/sidecar_normalize.py`.
    `skellytracker/tests/spec/test_sidecar_normalize.py` fails when the code of the two copies differs. It
    ignores the docstrings.
  - The byte copy of the `parity/` files of a `model` bundle is in
    `skellytracker/tests/sidecar/fixtures/parity/<model_id>/`. The format and the gate of these
    reference files are in the spec.
  - `skellyspecs` steps each spec version by its own rules. A release of this repository does not
    change it (freemocap/project ADR-3N10).
- The root [decision log](decisions/README.md) is in `decisions/`. The sidecar spec has its own
  [log](../skellyspecs/model-sidecars/decisions/README.md) in `model-sidecars/decisions/` of
  `../skellyspecs` ([section 5](#5-decision-log)).
- The files under `model-sidecars/proposals/` of `../skellyspecs` are informative records. Each
  record is a byte copy of a hand-over bundle version ([Tracked records](../skellyspecs/model-sidecars/model-addition-workflow/hand-over.md#tracked-records);
  [ADR-ZXD7](decisions/entries/ZXD7-bundle-process.md)).
- `skellyspecs` owns the exporter guide. Do not change the guide here
  ([ADR-S008](decisions/entries/S008-specs-pin-and-links-to-skellyspecs.md) item 4).
- `specs/sidecar-implementation-plan.md` is a tracked file, not a local plan. It holds the
  implementation-stage work. It stays until the user decides to delete it
  ([ADR-5WKW](decisions/entries/5WKW-implementation-work-in-the-plan.md)). Its heading "Reference
  examples" stays as a "Moved to" stub
  ([ADR-2XW6](decisions/entries/2XW6-process-entries-consolidation.md)).
- `research/` holds the research notes and their sources. It is a module:
  [`research/AGENTS.md`](research/AGENTS.md) gives the rules of a note
  ([ADR-9NC2](decisions/entries/9NC2-research-notes-folder.md);
  [ADR-Z8Q8](decisions/entries/Z8Q8-sources-and-research-module-in-the-kit.md)).

## 2. Skills

<!-- kit:skills -->
Load the skill that matches the task.
If your agent does not support skills, read the file `.agents/skills/<skill>/SKILL.md`.
The rules in this file also apply.
Edit and add skills only in `.agents/skills/`.
Claude Code reads `.claude/skills`, a local link to that folder, or a generated copy on Windows.
Run `uv run python tools/link_skills.py` once in each clone and each worktree to make it. The hook
`skills-link` then updates it.
An imported skill comes from another repository. Its folder has an `UPSTREAM.toml` that names the
source. [`.agents/skills/README.md`](.agents/skills/README.md) gives the source of each skill.
Do not edit an imported skill. `tools/upstream_skills.py check` fails when its text is not the
upstream text. Send a fix to the source. Then take the new release with
`uv run python tools/upstream_skills.py update <name>`.
Before you add or change a skill, an `AGENTS.md` or a `CLAUDE.md`, load the skill `writing-for-agents`.
<!-- /kit -->
Git tracks `.agents/skills/` and ignores `.claude/`.
Four skills of the spec work are in the sibling checkout `../skellyspecs`, in its `.claude/skills/`:
`author-sidecar`, `propose-sidecar-change`, `change-sidecar-spec` and `change-pipeline-spec`.
Exporter agents read them there. Each one names the session of each step. The steps of this
repository are: each response file, `skellytracker/tests/repo_tools/intake_gate.py`, the copies into the package, the item
of the implementation plan, the implementation, and `tools/run_checks.py` after a move of the pin.
Each skill or workflow step that runs a tool on bundle content gives the safety check of
[Session steps](../skellyspecs/model-sidecars/model-addition-workflow/hand-over.md#session-steps) before the
run ([ADR-AD33](decisions/entries/AD33-bundles-are-untrusted-input.md)).

| Skill | Runs in | Use it to |
|---|---|---|
| [`author-sidecar`](../skellyspecs/.claude/skills/author-sidecar/SKILL.md) | an exporter repo; the skill is in `skellyspecs` | Add a model: the intake, the sidecar, parity and the host-side reference implementations |
| [`propose-sidecar-change`](../skellyspecs/.claude/skills/propose-sidecar-change/SKILL.md) | an exporter repo, or `skellyspecs`; the skill is in `skellyspecs` | Write a spec change proposal for a near-miss or a gap, and record it as a `proposed` entry |
| [`change-sidecar-spec`](../skellyspecs/.claude/skills/change-sidecar-spec/SKILL.md) | `skellyspecs`, then this repository; the skill is in `skellyspecs` | Land a model, an accepted proposal or a reference implementation in the spec |
| [`implement-sidecar-section`](.agents/skills/implement-sidecar-section/SKILL.md) | this repository | Implement a spec section in the package code |
| [`change-pipeline-spec`](../skellyspecs/.claude/skills/change-pipeline-spec/SKILL.md) | `skellyspecs`, then this repository; the skill is in `skellyspecs` | Land a pipeline bundle or an accepted node proposal, or update pinned sidecar hashes after a re-export |
| [`implement-pipeline-node`](.agents/skills/implement-pipeline-node/SKILL.md) | this repository | Implement a node type of the pipeline spec in the package code |
| [`commit-files`](.agents/skills/commit-files/SKILL.md) | this repository | Make a commit, or add a recording, a camera frame, an image or another large file. A kit skill. `stack-commit` also applies to each commit |
| [`stack-commit`](.agents/skills/stack-commit/SKILL.md) | this repository | Commit, rebase and push on the working branch, and write a PR body. It holds the commit rules of this repository that `commit-files` does not hold |
| [`cite-entries`](.agents/skills/cite-entries/SKILL.md) | this repository | Cite decision entries in a reply, a plan, a PR body or a commit message |
| [`ask-the-user`](.agents/skills/ask-the-user/SKILL.md) | this repository | Ask the user a question, give options or report a rule change. It is the one place for the form of a question |
| [`brief-subagent`](.agents/skills/brief-subagent/SKILL.md) | this repository | Brief a sub-agent, and check its `path:line` claims before you use them |
| [`change-decision-log`](.agents/skills/change-decision-log/SKILL.md) | this repository | Add a decision entry, change a status, absorb or supersede an entry, or move a row of a log |
| [`update-docs-site`](.agents/skills/update-docs-site/SKILL.md) | this repository | Keep the pages of the docs site `skellytracker-docs/` true when the public API changes |
| [`change-ep-versions`](.agents/skills/change-ep-versions/SKILL.md) | this repository | Change a version of an EP wheel or of ONNX Runtime, or an `ep-` dependency group of `pyproject.toml` |
| [`lanes-and-worktrees`](.agents/skills/lanes-and-worktrees/SKILL.md) | this repository | Give work to a sub-agent or a lane, and make or remove a worktree. A kit skill. This repository states no way of work, so the way "one checkout" of the skill applies |
| [`kit-or-local`](.agents/skills/kit-or-local/SKILL.md) | this repository | Decide if a change of a kit text or of a text of the certify contract stays here or goes to its owner as a request. A kit skill |
| [`add-change-note`](.agents/skills/add-change-note/SKILL.md) | this repository | Write the change note of a change that a user or a caller can see. A kit skill |
| [`release-version`](.agents/skills/release-version/SKILL.md) | this repository | Find the next version, release it, or fix a failed version check. A kit skill |
| [`writing-for-agents`](.agents/skills/writing-for-agents/SKILL.md) | this repository | Write or review a skill, an `AGENTS.md` or a `CLAUDE.md`. An imported skill |

Before you change a version of an EP wheel or of ONNX Runtime, load the skill
[`change-ep-versions`](.agents/skills/change-ep-versions/SKILL.md). The versions are only in
`pyproject.toml`. `uv.lock` and `ep_lock.yaml` are made from it
([ADR-J6N5](decisions/entries/J6N5-ep-wheel-versions-in-pyproject.md)).

## 3. Install and Test

Use `uv run` for project commands. Do not depend on an activated virtual environment.

```sh
uv sync --all-extras                        # dev tools, MediaPipe; ONNX Runtime and onnx are base dependencies
uv run pre-commit install                   # hooks; once per clone, and again after .pre-commit-config.yaml changes
uv run python tools/link_skills.py          # the local .claude/skills; once per clone and per worktree
uv run python tools/run_checks.py           # the checks before each commit; stops at the first failure
uv run python tools/graphify_hooks.py install  # optional code graph; in each checkout, and again after tools/graphify_hook.sh changes
uv run pytest -m "not video"                # package tests and doc tests; must pass
uv run pytest tools/tests                   # doc tests only: links, decision log, private data, camera media, line ends, kit text
uv run pytest skellytracker/tests/spec      # the package against the specs of ../skellyspecs: examples, vectors, traceability
uv run pytest -o faulthandler_timeout=300   # all tests, with the video tests
uv run ruff check skellytracker/ tools/ decisions/scripts/  # lint
```

- `uv run python -m skellytracker` starts a live webcam demo. Do not run it without a camera and a
  display.
- The first test run needs network access.
  [`skellytracker/AGENTS.md`](skellytracker/AGENTS.md#tests) gives the test notes.
- Report each new test or CI failure to the user. Fix the failures of one root cause in one PR. Do
  not put other changes in that PR
  ([ADR-R39S](decisions/entries/R39S-test-fix-on-the-working-branch.md)).
- CI runs no real model before the 2.0.0 pre-release. The gate on the reference files of a model
  bundle runs on a developer system, and its result is evidence.
- Send no report to NVIDIA for the nvImageCodec hang, and no report to ONNX Runtime for the exit
  hang of the CUDA EP plugin.
- graphify is an optional local tool ([ADR-87B2](decisions/entries/87B2-local-graphify-code-graph.md)).
  It keeps a code graph in `graphify-out/` in the root of a checkout. Git ignores this folder.
  Do not commit a file from it. Git hooks update the graph after each commit, checkout, merge and
  rebase.
- If `graphify-out/graph.json` exists, run `uvx --from graphifyy==0.9.100 graphify query "<question>"`
  before you search the code. The subcommands `path "A" "B"` and `explain "X"` are also available.
  Run each `graphify` command of this section with the prefix `uvx --from graphifyy==0.9.100`.
  The graph can be older than the working tree. Read a file before you change it.
- Do not run `graphify install`, `graphify hook install` or a `graphify <agent> install` command.
  They write to `CLAUDE.md`, `AGENTS.md`, `.gitattributes`, the git config or agent settings.
- Do not run `/graphify`, `graphify extract`, `graphify label` or `graphify add` without the approval
  of the user. They can send files to an LLM or fetch URLs.

### Other systems only through certify

<!-- kit:other-systems -->
You can test only on the system that you work on. You can reach each other system only through the
self-test of the project and its report. Another system is another OS, or hardware that the system
that you work on does not have.
When you cannot verify a fact on the system that you work on, do not write a script or a manual
step for a person to run on another system. Add a check to the self-test.
Sections 5.5 and 5.6 of `certify-reports/report-format.md` of the skellyspecs repository tell how
to add a check, when a check can exist, and its level.
Mark the fact "not verified" until a report gives its result.
The one exception is a CI runner with no device. It can still run the checks that need no device.
Load the skill [`verify-on-other-systems`](.agents/skills/verify-on-other-systems/SKILL.md) for
this work.
<!-- /kit -->

In this repository, the self-test is `skellytracker.certify()`, and `skellytracker/tests/certify_suite/certify_platform.py` is
its full level. A validation run on another system is a certify run in a freemocap build
([ADR-Q7VQ](decisions/entries/Q7VQ-certify-rulings-of-2026-11-20.md) item 1).
`exempt_paths` in `[check_other_systems]` of `kit.toml` lists the paths that
`tools/check_other_systems.py` does not check: the package, the docs site, the CI workflows, the
certify tools and four scripts of decided entries
([ADR-1P6H](decisions/entries/1P6H-kit-1-0-layout-and-the-skipped-units.md)).
The refusal line of the tool says "see AGENTS.md, Project Rules". In this file, the rule is under
this heading.

## 4. Sidecar Rules

The sidecar rules are in [`model-sidecars/AGENTS.md`](../skellyspecs/model-sidecars/AGENTS.md) of
`../skellyspecs`. Read them before you change a sidecar, an example or the spec.
Change the spec, an example or a spec tool in `skellyspecs`, not here.

## 5. Decision Log

<!-- kit:decision-log -->
Read [`decisions/README.md`](decisions/README.md) and
[`open-work.md`](decisions/open-work.md) before you change sidecar code, a sidecar, an example, the spec, the PR workflow or these instructions.
For a task in a module with a log, also read the `decisions/README.md` and the
`decisions/open-work.md` of that module. The `AGENTS.md` of the module links to its log.
An entry goes in the log of a module only when each file that its Decision section names or
changes is in that module.
All other entries go in the root log, also each case that you cannot decide.
A new module log needs the approval of the user. The PR that adds it also adds its folder to
`module_logs` in the table `[check_decision_log]` of `kit.toml`.
Each log has a `README.md` with an Active table, a Proposed table and `## Open work`, an
`evidence.md` with the Evidence table, a `historical.md`, an `open-work.md` and its entry files in
`entries/`. The Rules and `template.md` are only in the root log.
All logs have one ID space. Do not add a module name to an ID.
When the scope of a module entry grows to more than one module, a new root entry supersedes it.
A tool is code that a test, a hook, a CI job, a skill or a workflow step runs, or code that writes a
tracked file. It is in the root `tools/`, also when only one module uses it. The one exception is a
tool that imports the product: it is in the product package. A tool has tests.
No file in `tools/` imports the product, also in a repo that skips `doc-checks.yml`.
The doc checks in CI install only the dev group.
`tools/tests/test_tools_import_no_product.py` checks this rule.
A script made the evidence for an entry or did its one-off job, and the entry names it. It is in
`scripts/` of the log that holds the entry. Its own tests, if any, are in `scripts/tests/`.
A script does not change after its entry is decided. When a step starts to run it, move it to
`tools/`, or to the product package when it imports the product, and add a test.
The [Rules](decisions/README.md#rules) of the index give the rules for reading a log.
Before you add or change an entry, a status or a row of a table, load the skill
[`change-decision-log`](.agents/skills/change-decision-log/SKILL.md). It gives the allowed edits, the status changes and
the other rules for a change that no tool checks. `tools/check_decision_log.py` checks the tables, the IDs and the
limits.
Add one entry for each new decision or measurement.
Get its ID from `uv run python tools/check_decision_log.py --new`.
End each commit subject that adds or changes an entry with `(ADR-<ID>)`.
Cite each entry as a Markdown link with `ADR-<ID>` as the link text, in upper case, for example
[ADR-0030](decisions/entries/0030-no-private-data.md).
This rule applies to each text that you write: a tracked file, a plan, a PR body and a reply to the
user. In a reply or a plan, the path is relative to the repository root or to the file.
A commit message cannot hold a working link. In the commit body, write `ADR-<ID>` with no link.
Cite an entry of another repository with the repository name and `ADR-<ID>`. Also link it with a
full-SHA permalink when the entry is on the default branch of that repository
(see the [Rules](.agents/skills/change-decision-log/SKILL.md#rules)).
<!-- /kit -->

<!-- kit:sources -->
Cite each source in the form of its kind:

- An external document, for example a paper, a vendor page, a docs page, a README, a licence or a
  model card: a citation marker and an entry in a bibliography file.
  [`CITATIONS.md`](CITATIONS.md) gives the form of a marker and of an entry.
- A measurement: the decision entry that holds it.
- Code: a permalink that pins a full commit SHA.

Keep the evidence of a measurement in this form:

- Track the script that made the measurement in `scripts/` of the log of its entry, in the commit
  of the entry. Remove private data from the script first. Do not decide an entry on a script that
  git does not track.
- Do not track the raw output of a run, for example logs, arrays and dumps. Keep it outside git.
  Delete it when the entry is decided.
- Write the numbers that the entry uses in the entry, or in a file in `evidence/` of its log. Give
  the tool and its version, the command, the number of runs and the spread.
- When a run cannot be made again, for example because the hardware or the data is gone, say so in
  the entry. Then a small summary file in `evidence/` replaces a new run.
- Do not change a decided entry that says that its script was not kept. Before a new decision uses
  its numbers, make the run again with a tracked script, in a new entry.

`references.bib` in the repository root and each decision log outside `research/` hold only the
source of a published or decided thing.
When the repository has a `research/` module, these rules also apply:

- Research-only work goes in `research/`: its note, and its sources in `research/references.bib`.
- Only a file under `research/` cites an entry of `research/references.bib`.
- A key is in one of the two bibliography files only.
- When the work of a research note is decided, move its sources to `references.bib` in the commit
  of the decision entry. Keep each key.
- `research/` is a module. Its `AGENTS.md` gives the rules of a research note. Its decision log is
  in `research/decisions/`.

`uv run pytest tools/tests` checks the markers and the bibliography files.
<!-- /kit -->

The rules of the two blocks above that are only for this repository:

- The block also applies before you change the agent instructions.
- For spec work, also read the [`README.md`](../skellyspecs/model-sidecars/decisions/README.md) and the
  [`open-work.md`](../skellyspecs/model-sidecars/decisions/open-work.md) of the spec log in
  `model-sidecars/decisions/` of `../skellyspecs`
  ([ADR-2XW6](decisions/entries/2XW6-process-entries-consolidation.md)).
- The one module log of this repository is `research/decisions/`
  ([ADR-Z8Q8](decisions/entries/Z8Q8-sources-and-research-module-in-the-kit.md)). The two spec logs
  moved to `skellyspecs` ([ADR-2DJ8](decisions/entries/2DJ8-spec-tools-with-no-package-import.md)).
- The citation rule also applies to an older entry with a lower-case file name.
- Cite a package file with the form of
  [Sources](../skellyspecs/model-sidecars/model-addition-workflow/rules.md#sources)
  ([ADR-S3VQ](decisions/entries/S3VQ-citation-markers-for-external-documents.md) item 2).
  `CITATIONS.md`, `tools/check_references.py`, `tools/test_references.py` and
  `tools/tests/test_references_repo.py` are kit files. `skipped_folders` in `[check_references]` of
  `kit.toml` lists the folders that the walk of `tools/check_references.py` skips
  ([ADR-Z8Q8](decisions/entries/Z8Q8-sources-and-research-module-in-the-kit.md)).
- A template in `model-sidecars/templates/` or `tracker-pipelines/templates/` of `../skellyspecs`
  ([ADR-Y753](decisions/entries/Y753-pipeline-templates-glue-vectors-and-taps-flag.md)) cites a
  skellytracker entry as `skellytracker ADR-<ID>`, with no link, because its copies leave this
  repository ([ADR-ESP4](decisions/entries/ESP4-one-home-for-each-workflow-rule.md)).
- The sources of the rules of the block: the module logs
  ([ADR-GN3D](decisions/entries/GN3D-module-decision-logs.md)), the `entries/` folder
  ([ADR-QPS7](decisions/entries/QPS7-decision-entries-in-an-entries-folder.md)), the tools and the
  scripts ([ADR-EY8R](decisions/entries/EY8R-tools-and-scripts.md)), the skill for log changes
  ([ADR-FJG4](decisions/entries/FJG4-evidence-file-and-the-skill-for-log-changes.md)), and the
  tool checks and the citation forms
  ([ADR-Z05A](decisions/entries/Z05A-essential-decision-log-rules.md)).

<!-- kit:kit-text -->
Some text of this repository comes from the agents and ADR kit of freemocap/project. This is each
file and each block that `kit.toml` lists in `[kit.hashes]`. A block is the text between the lines
`<!-- kit:<name> -->` and `<!-- /kit -->`. Do not delete the marker lines.
`uv run pytest tools/tests` runs `tools/kit_sync.py check`. It fails when such a text is not the
kit text.
To change such a text, add a decision entry, change the text, and run
`uv run python tools/kit_sync.py propose`. It writes the change into a local checkout of the kit:
the workspace folder above this repository, or the path in `kit` of `kit.toml`.
Ask the user before you run `propose`, unless the task names that kit change.
The kit change then needs its own PR to freemocap/project. Its commit subject cites the entry of
this repository.
To take a newer kit, run `uv run python tools/kit_sync.py pull`. It takes the newest kit release.
Name the kit version and the kit commit in the commit that takes it, for example
`Take kit version 1.2.0.`
<!-- /kit -->

<!-- kit:line-ends -->
Each text file uses LF line ends, on each system. The kit block of `.gitattributes` makes git
write LF, also when `core.autocrlf` is set. Do not change that block.
`tools/check_line_ends.py` fails a commit and CI when the index holds a CRLF line end.
To repair the index, run `git add --renormalize .` and commit the result by itself.
<!-- /kit -->

The kit is in `repo-kit/` of the
[freemocap/project](https://github.com/freemocap/project) repository. It is guidance, not a part
of the sidecar spec. It holds the rules of the decision log for a new repository.
A new repository starts with one `AGENTS.md` and one log. A repository with modules also takes the
nested `AGENTS.md` files, the `CLAUDE.md` files and the module-log rules.
Put this repository in the `repos/` folder of a checkout of that repository.
`tools/kit_sync.py` finds the kit there. Without such a checkout, `pull` takes the newest kit release.
The sync goes two ways: `pull` takes the kit text, and `propose` gives a change of the kit text of
this repository back to the kit
([ADR-1P6H](decisions/entries/1P6H-kit-1-0-layout-and-the-skipped-units.md)).
Link the kit PR in freemocap/project from the PR of this repository.
The kit is a hub. It also takes the rules of other repositories, so it can hold a rule that this
repository does not state. A rule of the kit applies here only when a `pull` brings its unit.
`kit.toml` holds the values of this repository: `[sync]` gives the units that this repository does
not take, `[values]` fills the placeholders of the kit text, and a table for each check tool gives
its values, for example the module logs, the limits, the allowed addresses and the golden paths.
Change a value of a tool only in `kit.toml`, not in the tool. Do not edit the table `[kit]`.
The kit decision log must stay valid. The tests of freemocap/project check it.
Change the text of a kit template outside its units by hand when a rule of this log changes
([ADR-Z05A](decisions/entries/Z05A-essential-decision-log-rules.md)).

## 6. Git Rules

<!-- kit:plans-folder -->
- `plans/` is a local working folder. Git ignores it. Do not commit it. Do not cite or link to
  `plans/`, or cite the content of a plan
  ([ADR-0030](decisions/entries/0030-no-private-data.md)).
  <!-- /kit -->
- In this repository, the rule for `plans/` started in
  [ADR-0001](decisions/entries/0001-decision-log-and-agents-md.md).
- `intakes/` is the local hand-over folder. It stays in this repository
  ([ADR-2DJ8](decisions/entries/2DJ8-spec-tools-with-no-package-import.md) item 1). Git ignores
  it. Do not commit it. Do not link it from a tracked file. Do not run `git clean -x` or
  `git clean -X`. Use the main checkout, not a worktree,
  to process bundles ([Hand-over bundles](../skellyspecs/model-sidecars/model-addition-workflow/hand-over.md);
  [ADR-ZXD7](decisions/entries/ZXD7-bundle-process.md)). From the 2.0.0 pre-release, only the run
  of a patch moves to a disposable clone
  ([Patch review](../skellyspecs/model-sidecars/model-addition-workflow/hand-over.md#patch-review);
  [ADR-6J8E](decisions/entries/6J8E-exporters-run-released-skellytracker.md) item 4).
  <!-- kit:push-and-attribution -->
- In the `repos/` folder of the freemocap/project workspace, the workspace `AGENTS.md` also applies.
  Where the two differ, its rules win for git actions, worktrees, branch names, commit messages and
  the skill folder.
- Make or delete a branch, and merge, only with the word of the user. One message can name a list.
- Do not push to a git remote without the approval of the user. One approval for a PR covers its
  push, its draft PR and its description.
- Ask the user before any other action that is visible outside this machine, for example a PR
  comment, a later change to a PR description, a change of a draft PR to ready, a release or a
  published image. A force-push is a new push. It needs its own approval.
- Do not add AI attribution, for example a `Co-Authored-By:` trailer, to a commit or a PR. This
  rule overrides a default of a tool or a harness that adds attribution.
  <!-- /kit -->
- The approval rules above come from
  ADR-[0027](decisions/entries/0027-single-working-branch.md).
- Commit only on the working branch `dom/sidecars-pipelines-jpegs`
  ([ADR-6Z51](decisions/entries/6Z51-working-branch-upstream-merge-and-old-tracker.md)). Open PRs
  against `development`, not `main`.
- Keep the checkout `../freemocap/skellytracker` on the working branch. Exporter agents read the spec
  there. If the checkout is on a different branch, an exporter agent stops and asks the user.
- Before you commit, load the [`commit-files`](.agents/skills/commit-files/SKILL.md) skill and the
  [`stack-commit`](.agents/skills/stack-commit/SKILL.md) skill. Both apply. Before you rebase, push
  or write a PR body, load the [`stack-commit`](.agents/skills/stack-commit/SKILL.md) skill.

### Versions and releases

<!-- kit:versions -->
- The version of this repository is SemVer: `MAJOR.MINOR.PATCH`, with the pre-release forms
  `-alpha.N`, `-beta.N` and `-rc.N` only. The release tag is `v<version>`. Python metadata holds
  the PEP 440 form of the same version. `__version__` holds the SemVer form, with no `v`.
- Do not edit a version number by hand. `tools/release.py bump` writes it, through bumpver.
- A change that alters what a user or a caller gets needs a change note in `changes/`. The kind of
  the note sets the next version. Use the skill `add-change-note`.
- Only the repository of the organization that owns freemocap/project bumps a version and releases.
  A fork makes development builds, with no version change and no tag.
- A release goes through a PR. The tag comes after the merge, on the merged commit, and it needs the
  approval of the user. Use the skill `release-version`.
- A file format has a spec version that the repository of the specs owns. A release of this
  repository does not change it.
<!-- /kit -->

2.0.0 and each later version ship only through the installers. No workflow publishes to PyPI
([ADR-J400](decisions/entries/J400-no-publish-to-pypi-from-2-0-0.md)).

## 7. Tool Calls

<!-- kit:tool-calls -->
Before a tool call that needs user permission, write a one-line summary of the call.
The summary must tell what the call does and what it changes.
Write the summary in the message text, not only in the tool description.
<!-- /kit -->

## 8. Private Data

<!-- kit:private-data -->
This repository is public, or it can become public. Git history is permanent
([ADR-0030](decisions/entries/0030-no-private-data.md)).
Do not write these in a tracked file, a commit message or a PR body:

- a credential, a token, a password or a private key;
- an absolute path in a user folder;
- a hostname or a user name in prose;
- an email address that is not on the allowlist of `tools/check_private_data.py` and `kit.toml`;
- a private URL or a private IP address;
- a raw dump of `env`, `pip list`, `nvidia-smi` or `docker inspect`.

- Use paths relative to the repository, for example `../OpenMMLab-Exporter/notes/`.
- Give a measurement as a summary with its tool and its version.
- A report field or a test fake can contain a hostname.
- Text from `plans/` must obey these rules before it goes into a tracked file.
- To also block a hostname or a user name, put it in `.private-terms` in the repository root. Git
  ignores that file. Do not commit it.
- If you find private data in a tracked file, remove it with a redaction edit. Then tell the user,
  because git history keeps the data. Also revoke a leaked credential.
- The pre-commit hook runs `gitleaks`, `tools/check_private_data.py` and
  `tools/check_camera_media.py` on the files of the commit. CI runs `gitleaks` on each push and PR.
  `uv run pytest tools/tests` and CI run `tools/check_private_data.py` on each file of the
  repository. `.gitleaks.toml` holds the reviewed false positives.
- The commit-msg hook warns about AI attribution. If you are an AI agent and you see
  this warning, tell the user.
- Turn on secret scanning and push protection for a private repository on the day that it becomes
  public.

Do not commit a camera recording (video or audio) or a camera frame (a still image or a raw frame
from a camera), except a golden reference file. These files are large, and they can contain private
information. Load the [`commit-files`](.agents/skills/commit-files/SKILL.md) skill before each
commit. It gives the rules for camera media.
<!-- /kit -->

The private-data rules of this repository, after the kit block above:

- This repository is public
  ([ADR-FDTD](decisions/entries/FDTD-evidence-sources-and-exporter-permalinks.md)).
- The still frames that the project chooses from the freemocap recording go into this repository,
  in a golden folder. freemocap states their licence and the name to credit. Each person in a
  frame agrees in writing to the public, permanent use.
- The certify model files stay on the personal Hugging Face account until the 2.0.0 release. Before
  that release, they move to an account of the freemocap organisation.
- The `-nvidia-offline` installer holds the NVIDIA libraries of the packs `cuda` and `trt-rtx` and
  of the component `gpu-jpeg-cu13`, with a notice and the licence texts of NVIDIA.
  [`ADDITIONAL-PERMISSION.md`](ADDITIONAL-PERMISSION.md) beside `LICENSE` holds the additional
  permission under section 7 of the GNU AGPL version 3 for a combination with the NVIDIA CUDA
  runtime, cuBLAS, cuDNN, nvJPEG and TensorRT for RTX. The user approved its text, and the user can
  grant it for skellytracker and for freemocap. `README.md` names the file. A library that the text
  does not name has no permission: a new NVIDIA library in a pack needs a change of the text and a
  new decision entry. freemocap adds the same text in its own repository before its first
  `-nvidia-offline` installer.
- The user accepts the licences of the dependencies. Do not scan the repositories or their
  dependencies for third-party GPL or AGPL code.
- `kit.toml` holds the values of the private-data check and of the camera-media check:
  `allowed_emails` and `allowed_term_urls` in `[check_private_data]`, and `golden_paths` in
  `[check_camera_media]`. The one golden folder is the test frames of the package
  ([ADR-9VN4](decisions/entries/9VN4-no-camera-recordings-or-frames-in-git.md)).
- Before each commit, also load the [`stack-commit`](.agents/skills/stack-commit/SKILL.md) skill.
- A GitHub permalink to a repo of a freemocap exporter is not a private URL. This is also true when
  the repo is private. The permalink can contain the user name of the account that owns the repo. Do
  not write that user name in prose
  ([ADR-FDTD](decisions/entries/FDTD-evidence-sources-and-exporter-permalinks.md)). Do not put that user
  name in `.private-terms`. The check would then fail on each permalink.
- The commit-msg hook is from
  ADR-[p3n3](decisions/entries/p3n3-ai-attribution-warning.md).
