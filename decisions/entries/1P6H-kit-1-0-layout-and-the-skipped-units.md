# 1P6H — This repository takes the layout of kit 1.0.0, with its skills in .agents/skills

**Status:** accepted, 2026-12-14 (user; PR: pending). It stays `accepted`: no absorb document states item 2 and item 4.

## Decision

This entry supersedes [ADR-Q1NY](Q1NY-two-way-kit-sync-in-skellytracker.md) in full.

1. **Layout.** The kit is in `repo-kit/` of freemocap/project. The skills of this repository are in
   `.agents/skills/`, and `.claude/skills` is a local link that git ignores
   ([Section 2](../../AGENTS.md#2-skills)). [`README.md`](../../.agents/skills/README.md) of that
   folder gives the source of each skill. The spec skills stay in `.claude/skills/` of
   `../skellyspecs` until that repository takes the same layout.
2. **Skipped units.** `[sync] skip` of `kit.toml` lists each skipped unit with its reason:
   - `doc-checks.yml`, because `tests-fast.yml` runs the same tests;
   - the block `tests`, because the first test run downloads its files
     ([Tests](../../skellytracker/AGENTS.md#tests));
   - the UI style unit, because this repository has no UI.
   The versions unit, with its workflow `versions.yml`, the secret scan `secrets.yml` and the hook
   blocks are taken.
   `default_install_hook_types` stays without post-checkout and post-merge:
   `tools/graphify_hooks.py install` refuses when another hook has these places ([ADR-87B2](87B2-local-graphify-code-graph.md)). Run `tools/link_skills.py` by hand in
   each new clone and each new worktree.
3. **Kept rules of Q1NY that a heading states.** [Section 5](../../AGENTS.md#5-decision-log) states
   the two-way sync, the kit as a hub, the values in `kit.toml`, the kit text and the line ends.
   [Section 2](../../AGENTS.md#2-skills) states that `commit-files` and `stack-commit` both apply to
   each commit. The [Rules](../../.agents/skills/change-decision-log/SKILL.md#rules) of the skill
   state the rules for a change to a log. [Section 6](../../AGENTS.md#6-git-rules),
   [Section 8](../../AGENTS.md#8-private-data) and the
   [workflow](../../../skellyspecs/model-sidecars/model-addition-workflow/README.md#model-addition-workflow)
   state the rest of its item 6.
4. **Kept rules of Q1NY that no heading states.**
   - Local rules are never lost. A block takes the kit text, and each local rule, sentence and
     citation stays as repository text directly after the block. A local rule that contradicts a
     block keeps the block in `[sync] skip`. A check tool that would lose a check is skipped.
   - `--new` draws each valid new ID with the same probability.
   - No stub stays at an old path. A moved file gets its links repaired. `evidence/` stays in the
     log folder. A decided entry gets only its link repairs and one link-repair `_Edited` line.
   - A link to a deleted file becomes code text, a link repair.
   - `noreply@anthropic.com` stays on the private-data allowlist. `verbose: true` shows the output
     of the attribution hook.
   - A new implementation-stage item goes in the not-started stage that it belongs to, or in a new
     stage before the release stage. A done plan item is removed.
   - A decided entry that links to the old kit folder keeps its full-SHA permalink. A plain-text
     path in an older entry stays.
   - `(decision 0001)` in a kit unit is the kit entry 0001, not
     [ADR-0001](0001-decision-log-and-agents-md.md) of this log.

## Reason

- The user: migrate now, on the working branch, before the first kit release.
- `tools/kit_sync.py` of the old layout does not find the kit in its new folder.

## Evidence

- The migration took kit commit `7bf7f12b3bf5`. The versions unit came in a second pull, of kit commit
  `130af62de74c`, after the move of the version to SemVer
  ([ADR-1Q10](1Q10-the-version-is-semver-from-2-0-0-alpha-0.md)). A third pull took kit commit
  `2fb52f517e25`, and a fourth took `ffa076995d77`. Each one is version `1.0.0-alpha.0`.
- The certify report format moved from `skellycertify` to `certify-reports/report-format.md` of
  `skellyspecs`. The fourth pull changed the values of `kit.toml` that name it. The pinned commit
  of `skellyspecs` does not have this file yet.
