#!/usr/bin/env python3
"""Write ``skellytracker/_build_info.py`` before a build (decision MY35).

Usage: ``python tools/write_build_info.py [ROOT]``

ROOT is the root of the git checkout. The default is the folder above ``tools/``. The release workflow
``.github/workflows/flit_publish_to_pypi.yml`` runs the tool before ``flit build``. flit puts each file of the
package folder in the wheel, also a file that git ignores, so the wheel holds the file.

The file has ``COMMIT``, the full commit of ``HEAD``, and ``TREE_MODIFIED = False``. ``certify()`` reads the two
values for the block ``package`` of its report. The tool first deletes an older file. Then it exits 1 and writes no
file when the tree is not the commit: ``git status`` shows a change or a new file, or the package folder holds a
file that git ignores (not a ``__pycache__`` folder). Standard library only.

shortcut: this check is stricter than the tree rule of ``certify-tree-rule.toml``; use the rule when a build must
pass with a changed doc.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PACKAGE = "skellytracker"


def write(root: Path) -> list[str]:
    """Write the build file of the checkout ``root``. Return the lines of ``git status`` that stop the build."""
    target = root / PACKAGE / "_build_info.py"
    target.unlink(missing_ok=True)

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout  # noqa: S603, S607

    lines = git("status", "--porcelain").splitlines()
    lines += [line for line in git("status", "--porcelain", "--ignored", "--", PACKAGE).splitlines()
              if line.startswith("!!") and "__pycache__" not in line]
    if not lines:
        target.write_text(f'COMMIT = "{git("rev-parse", "HEAD").strip()}"\nTREE_MODIFIED = False\n', encoding="utf-8", newline="\n")
    return lines


def main(argv: list[str]) -> int:
    lines = write(Path(argv[0]) if argv else Path(__file__).resolve().parents[1])
    for line in lines:
        print(f"write_build_info: the tree is not the commit: {line}", file=sys.stderr)
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
