# QD6K — Models come as PRs to the working branch, and CI runs the quick set on them

**Status:** absorbed into [`AGENTS.md`](../../AGENTS.md#repository-instructions), [`AGENTS.md#3-install-and-test`](../../AGENTS.md#3-install-and-test), [`AGENTS.md#6-git-rules`](../../AGENTS.md#6-git-rules), 2026-12-23 (user; PR: pending).

## Decision

1. This repository follows skellyspecs ADR-S0TT: a model comes as a PR from a fork to the working branch.
   No new bundle goes to `intakes/`. This changes the hand-over of
   [ADR-ZXD7](ZXD7-bundle-process.md), item 1 of [ADR-AD33](AD33-bundles-are-untrusted-input.md) and
   item 2 of [ADR-6J8E](6J8E-exporters-run-released-skellytracker.md). The other rules of these entries stay.
2. A PR to `dom/sidecars-pipelines-jpegs` runs the quick set of
   [ADR-EB5Y](EB5Y-quick-ci-on-each-push-and-full-ci-on-each-upstream-pr.md). It runs no macOS job.
3. `.github/pull_request_template.md` gives the place of each file of a model PR. `intake.md` goes beside
   the reference files of its model, in `skellytracker/tests/sidecar/fixtures/parity/<model_id>/`.

## Reason

- A push to a fork runs no workflow in this repository. The PR trigger named only `main` and
  `development`, so a model PR of an outside contributor started no check.
- The page "Submit your work" of skellyspecs names a PR template of this repository. It did not exist.
- An agent chose the place of `intake.md`. No rule gave one. The folder already holds the evidence of the
  same model.

## Consequences

- A PR from a branch of this repository runs the quick set two times: for the push and for the PR.
- When the working branch gets another name, the four workflows change with it.
