---
name: change-ep-versions
description: Use this skill in skellytracker before you change a version of an EP wheel or of ONNX Runtime, add or remove a wheel of an EP pack, or edit an `ep-` dependency group, an index or `override-dependencies` in `pyproject.toml`. Use it also when the hook `ep-lock` stops a commit, and when `tools/ep_catalog.py --check` says that `ep_lock.yaml` does not agree with `uv.lock`.
---

# Change a version of an EP wheel or of ONNX Runtime

This skill uses ASD-STE100 Simplified Technical English.

The version of each EP wheel is in one place: an `ep-` dependency group of `pyproject.toml`
([ADR-J6N5](../../../decisions/entries/J6N5-ep-wheel-versions-in-pyproject.md)). Two files are made
from it. Do not edit them by hand:

| File | Made by |
|---|---|
| `uv.lock` | `uv lock` |
| `skellytracker/core/eps/ep_lock.yaml` | `uv run python tools/ep_catalog.py --refresh` |

`skellytracker/core/eps/ep_catalog.yaml` holds no version, no package name and no index. A pack row
names its group with `group`.

## Steps

1. Edit the pin in `pyproject.toml`.
   - An EP wheel: its entry in the `ep-` group. Each entry is one exact pin, `name==version`. The
     first entry of a group is the plugin wheel. The order of the group is the wheel order of the
     pack. A marker gives the platforms of an entry.
   - ONNX Runtime: the pins `onnxruntime`, `onnxruntime-windowsml` and `windowsml[with-ort]` of
     `dependencies`, and `onnxruntime` in `override-dependencies` of `[tool.uv]`. The two
     `onnxruntime` pins must be equal. `uv run python skellytracker/tests/repo_tools/onnx_stack.py solve` finds a set that
     obeys each rule, and `apply` writes it. The docstring of the tool gives the rules.
   - One package in two groups must have one version in the two groups, for example
     `nvidia-cuda-runtime` in `ep-cuda` and `ep-gpu-jpeg`.
2. A new group needs a pack row or a component row in `ep_catalog.yaml` with `group: <name>`. A wheel
   from an index that is not PyPI needs a `[[tool.uv.index]]` block with `explicit = true` and a row
   in `[tool.uv.sources]`.
3. Do not put a GPU package in `dependencies` or in an extra. A default `uv sync` must install no
   `ep-` group.
4. Run `uv lock`.
5. Run `uv run python tools/ep_catalog.py --refresh`. It uses the network.
6. Run `uv run python skellytracker/tests/repo_tools/onnx_stack.py check`. It prints the set hash. A new wheel of a `ready`
   pack gives a new set hash. Then `ep_evidence.yaml` needs a new row with `source: maintainer` for
   each OS, from a certify report. A new package version also needs its telemetry row. The docstring
   of `skellytracker/tests/repo_tools/onnx_stack.py` gives the two rules.
7. A new version of a pack needs the `ort` claim of its pack row: the ONNX Runtime versions that the
   vendor tested, or `verified_by_us`.
8. Run `uv run pytest tools/tests/test_ep_catalog.py skellytracker/tests/repo_tools/test_onnx_stack.py`.
9. Commit `pyproject.toml`, `uv.lock` and `ep_lock.yaml` in one commit, with `ep_catalog.yaml` and
   `ep_evidence.yaml` when they change.
10. You cannot test a pack of an other OS or of a GPU that your system does not have. Mark it "not
    verified" until a certify report gives the result
    ([Other systems only through certify](../../../AGENTS.md#other-systems-only-through-certify)).

## Guards

- The pre-commit hook `ep-lock` runs `tools/ep_catalog.py --check` for a commit that holds
  `pyproject.toml`, `uv.lock`, `ep_catalog.yaml` or `ep_lock.yaml`. It uses no network. It stops the
  commit when `ep_lock.yaml` does not agree with `uv.lock`. Then do steps 4 and 5.
- A store that holds a pack of the old version shows the pack as not installed. Install it again
  with `uv run skellytracker-eps install <key>`.

## The hook of the agent

`.claude/settings.json` is a local file. Git ignores it. Each checkout adds this hook by hand, in
the list `hooks.PostToolUse` of that file. The hook tells the agent to load this skill after it
edits `pyproject.toml`:

```json
{
  "matcher": "Edit|Write|MultiEdit",
  "hooks": [
    {
      "type": "command",
      "command": "grep -qE '\"file_path\": *\"[^\"]*pyproject\\.toml\"' && { echo 'pyproject.toml changed. For a version of an EP wheel or of ONNX Runtime, load the skill change-ep-versions.' >&2; exit 2; }; exit 0"
    }
  ]
}
```
