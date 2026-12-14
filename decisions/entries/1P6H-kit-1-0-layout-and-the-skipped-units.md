# 1P6H — This repository takes the layout of kit 1.0.0, with its skills in .agents/skills, and skips the versions unit

**Status:** accepted, 2026-12-14 (user; PR: pending). It stays `accepted`: no absorb document states item 2 and item 4.

## Decision

This entry supersedes [ADR-Q1NY](Q1NY-two-way-kit-sync-in-skellytracker.md) in full.

1. **Layout.** The kit is in `repo-kit/` of freemocap/project. The skills of this repository are in
   `.agents/skills/`, and `.claude/skills` is a local link that git ignores
   ([Section 2](../../AGENTS.md#2-skills)). [`README.md`](../../.agents/skills/README.md) of that
   folder gives the source of each skill. The spec skills stay in `.claude/skills/` of
   `../skellyspecs` until that repository takes the same layout.
2. **Skipped units.** `[sync] skip` of `kit.toml` lists each skipped unit with its reason:
   - the three workflow files: the user owns `.github/workflows/`;
   - the versions unit. The version of this repository was CalVer at the pull. It is SemVer now
     ([ADR-1Q10](1Q10-the-version-is-semver-from-2-0-0-alpha-0.md)). The pull after the kit fixes its
     release tool takes these units;
   - the block `local-hooks`, because it holds the hook of `tools/release.py` and the post-checkout
     and post-merge hook `skills-link-make`. `tools/graphify_hooks.py install` refuses when another
     hook has these places ([ADR-87B2](87B2-local-graphify-code-graph.md)). The local block holds each
     other hook. Run `tools/link_skills.py` by hand in each clone and each worktree;
   - the table of skill sources, because it links skills that this repository does not take;
   - the block `tests`, because the first test run downloads its files
     ([Tests](../../skellytracker/AGENTS.md#tests));
   - the UI style unit, because this repository has no UI;
   - `tools/move_agent_history.py`, its test and the test of `tools/link_skills.py`, because the two
     test files fail on Windows. Take them when the kit fixes the tests.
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
- The version of this repository was CalVer, `v2024.09.1019`, at the pull. `tools/release.py` accepts only SemVer.

## Evidence

Kit commit `7bf7f12b3bf5`, version `1.0.0-alpha.0`, 2026-12-14. `tools/release.py check` of that
commit ran one time on a copy of `pyproject.toml` and `skellytracker/__init__.py` with an empty
`[versioning]` table. It ended with exit status 1 and this line:
`pyproject.toml: current_version 'v2024.09.1019' does not match 'vYYYY.0M.BUILD[-TAG]'`.
The hook `versions` runs this command on each commit, and `versions.yml` runs it on each PR and on
each release tag. The kit says that the check passes with no bumpver config. This repository has one.

On Windows 11, `uv run pytest tools/tests` gave 4 failures in the kit tests, in one run: 3 in
`test_move_agent_history.py` (`/work/camera` is not an absolute path on Windows) and 1 in
`test_link_skills.py` (WinError 1314).

## Alternatives rejected

- Delete `[tool.bumpver]` so that the check passes: the version config is the work of the user.
- Take the skills `add-change-note` and `release-version` now: their commands fail here.

## Open work

- Take the versions unit after the kit fixes its release tool ([open-work.md](../open-work.md)).
- Take the skipped tests after the kit fixes them ([open-work.md](../open-work.md)).
