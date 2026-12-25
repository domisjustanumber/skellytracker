"""Check and fetch the pinned commit of the sibling checkout `../skellyspecs` (decision 2DJ8).

The sidecar spec, the pipeline spec and the exporter guide are in the repository `skellyspecs`. This
repository reads them from the sibling folder `../skellyspecs`. The table `[tool.skellyspecs]` of
`pyproject.toml` gives the pin: `repository` is the address that `checkout` clones, and `commit` is
the full SHA of the commit that this repository agrees with. `skellytracker/tests/test_skellyspecs.py`
runs the conformance suites at the same pin.

    uv run python tools/skellyspecs_pin.py check            # the sibling checkout holds the pinned commit
    uv run python tools/skellyspecs_pin.py check --exact    # also: its HEAD is the pinned commit
    uv run python tools/skellyspecs_pin.py checkout         # clone the sibling at the pin, when it is not there

`checkout` makes the folder only when it does not exist. It never changes a checkout that exists: a
person or another session owns it. CI runs `checkout` and then `check --exact`. Standard library
only. `use_spec_tools` lets a tool or a test of this repository import a spec tool of the sibling,
for example `intake_bundle`.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIBLING = "skellyspecs"
SPECS = ROOT.parent / SIBLING  # the sibling checkout: the root of the specs and of the spec tools
_FULL_SHA = re.compile(r"^[0-9a-f]{40}$")


def use_spec_tools(*subfolders: str) -> None:
    """Put `../skellyspecs/tools` and its given subfolders at the end of `sys.path`.

    Only the tools of the exporter workflow and their tests call it. Do not add a caller: a test
    against the spec is a test of a conformance suite in `skellyspecs`.

    A file of this repository with the same name, for example `kit_config.py`, still wins.
    """
    for folder in (SPECS / "tools", *(SPECS / "tools" / name for name in subfolders)):
        if str(folder) not in sys.path:
            sys.path.append(str(folder))


def pin(root: Path = ROOT) -> tuple[str, str]:
    """Return `(repository, commit)` of the table `[tool.skellyspecs]` of `root/pyproject.toml`."""
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    table = data.get("tool", {}).get("skellyspecs", {})
    repository, commit = table.get("repository", ""), table.get("commit", "")
    if not repository or not _FULL_SHA.match(commit):
        raise SystemExit("pyproject.toml [tool.skellyspecs]: give `repository` and a `commit` of 40 hex characters")
    return repository, commit


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess:
    git = shutil.which("git")
    if git is None:
        raise SystemExit("skellyspecs pin: git is not on the PATH")
    return subprocess.run([git, "-C", str(folder), *args], capture_output=True, text=True, check=False)  # noqa: S603


def problems(root: Path = ROOT, *, exact: bool = False) -> list[str]:
    """Return the reasons why the sibling checkout does not agree with the pin."""
    _, commit = pin(root)
    sibling = root.parent / SIBLING
    if not (sibling / ".git").exists():
        return [f"no checkout at ../{SIBLING}; run `uv run python tools/skellyspecs_pin.py checkout`"]
    if _git(sibling, "cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
        return [f"../{SIBLING} does not have the pinned commit {commit}; run `git fetch` there"]
    head = _git(sibling, "rev-parse", "HEAD").stdout.strip()
    if exact and head != commit:
        return [f"../{SIBLING} is at {head}, and the pin is {commit}"]
    return []


def checkout(root: Path = ROOT) -> str:
    """Clone the sibling at the pin when the folder does not exist. Return what the function did."""
    repository, commit = pin(root)
    sibling = root.parent / SIBLING
    if sibling.exists():
        return f"../{SIBLING} exists; not changed"
    done = _git(root.parent, "clone", "--quiet", "--no-checkout", repository, str(sibling))
    if done.returncode != 0:
        raise SystemExit(f"skellyspecs pin: git clone failed: {done.stderr.strip()}")
    done = _git(sibling, "checkout", "--quiet", "--detach", commit)
    if done.returncode != 0:
        raise SystemExit(f"skellyspecs pin: the clone does not have {commit}: {done.stderr.strip()}")
    return f"../{SIBLING} cloned at {commit}"


def main(argv: list[str]) -> int:
    if argv == ["checkout"]:
        print(f"skellyspecs pin: {checkout()}")
        return 0
    if argv in (["check"], ["check", "--exact"]):
        found = problems(exact="--exact" in argv)
        for line in found:
            print(f"skellyspecs pin: {line}")
        if not found:
            print(f"skellyspecs pin: ../{SIBLING} agrees with {pin()[1]}")
        return 1 if found else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
