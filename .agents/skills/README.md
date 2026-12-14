# Skills

Each skill of this repository is in `.agents/skills/<name>/SKILL.md`.
[`AGENTS.md`](../../AGENTS.md#2-skills) tells when to load each skill. This file gives the source of
each skill.

<!-- kit:skill-sources -->
A skill has one of three sources:

- **Kit:** the agents and ADR kit of freemocap/project writes it. `tools/kit_sync.py pull` updates it.
- **Imported:** another repository writes it. Its folder has an `UPSTREAM.toml` with the source, the
  release tag and the SHA-256 of each file. Do not edit it. `tools/upstream_skills.py check` fails
  when its text is not the upstream text.
- **Local:** this repository writes it.

A skill with no link is one that a repository can skip (`skip` in `kit.toml`).

| Skill | Source |
|---|---|
| [`commit-files`](commit-files/SKILL.md) | Kit |
| [`change-decision-log`](change-decision-log/SKILL.md) | Kit |
| [`kit-or-local`](kit-or-local/SKILL.md) | Kit |
| [`lanes-and-worktrees`](lanes-and-worktrees/SKILL.md) | Kit |
| `verify-on-other-systems` | Kit |
| `add-change-note` | Kit |
| `release-version` | Kit |
| `ui-style-system` | Kit. Only for a repository with a UI. |
| [`writing-for-agents`](writing-for-agents/SKILL.md) | Imported through the kit: [mattpocock/skills](https://github.com/mattpocock/skills), MIT licence. The tag is in its `UPSTREAM.toml`. |
<!-- /kit -->

This repository does not take `ui-style-system`: it has no UI. In `change-decision-log`, the rules
after the kit blocks are local.

| Skill | Source |
|---|---|
| [`ask-the-user`](ask-the-user/SKILL.md) | Local |
| [`brief-subagent`](brief-subagent/SKILL.md) | Local |
| [`change-ep-versions`](change-ep-versions/SKILL.md) | Local |
| [`cite-entries`](cite-entries/SKILL.md) | Local |
| [`implement-pipeline-node`](implement-pipeline-node/SKILL.md) | Local |
| [`implement-sidecar-section`](implement-sidecar-section/SKILL.md) | Local |
| [`stack-commit`](stack-commit/SKILL.md) | Local |
| [`update-docs-site`](update-docs-site/SKILL.md) | Local |
