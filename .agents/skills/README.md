# Skills

Each skill of this repository is in `.agents/skills/<name>/SKILL.md`.
[`AGENTS.md`](../../AGENTS.md#2-skills) tells when to load each skill. This file gives the source of
each skill:

- **Kit:** the agents and ADR kit of freemocap/project writes it. `tools/kit_sync.py pull` updates it.
- **Imported:** another repository writes it. Its `UPSTREAM.toml` gives the source and the release tag.
- **Local:** this repository writes it.

| Skill | Source |
|---|---|
| [`commit-files`](commit-files/SKILL.md) | Kit |
| [`kit-or-local`](kit-or-local/SKILL.md) | Kit |
| [`lanes-and-worktrees`](lanes-and-worktrees/SKILL.md) | Kit |
| [`verify-on-other-systems`](verify-on-other-systems/SKILL.md) | Kit |
| [`change-decision-log`](change-decision-log/SKILL.md) | Kit blocks, and local rules after them |
| [`writing-for-agents`](writing-for-agents/SKILL.md) | Imported through the kit: [mattpocock/skills](https://github.com/mattpocock/skills), MIT licence |
| [`ask-the-user`](ask-the-user/SKILL.md) | Local |
| [`brief-subagent`](brief-subagent/SKILL.md) | Local |
| [`change-ep-versions`](change-ep-versions/SKILL.md) | Local |
| [`cite-entries`](cite-entries/SKILL.md) | Local |
| [`implement-pipeline-node`](implement-pipeline-node/SKILL.md) | Local |
| [`implement-sidecar-section`](implement-sidecar-section/SKILL.md) | Local |
| [`stack-commit`](stack-commit/SKILL.md) | Local |
| [`update-docs-site`](update-docs-site/SKILL.md) | Local |
