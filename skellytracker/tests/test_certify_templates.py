"""The template file `certify-templates.toml` passes the checker of skellyspecs and has an entry for each code.

`failure-text.md` of `../skellyspecs/certify-reports/` is the contract of the file. The checker
`tools/check_certify_templates.py` of the sibling checkout checks the rules of the contract. This test
gives the checker each reason code that this package can write: the codes of `REASON_CODES.md` that a
check or a cleanup step writes, and the codes of `REASONS` of the JPEG certification with `-` in place of
`_`, as the report writes them. An exception with no code of the package gives the common code `raised`,
with its class name as the fact `error` (ADR-9BCA of skellyspecs). The common codes of the format have their entries in
`common-templates.toml` of skellyspecs. The test reads the source files only, so it needs no
dependency of the package.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "skellytracker"
TEMPLATES = ROOT / "certify-templates.toml"
sys.path.insert(0, str(ROOT / "tools"))
from skellyspecs_pin import SPECS  # noqa: E402

CHECKER = SPECS / "tools" / "check_certify_templates.py"
COMMON = SPECS / "certify-reports" / "common-templates.toml"
CODE = re.compile(r"`([a-z0-9][a-z0-9-]*)`")
# The common codes of section 5.3 of the format: `common-templates.toml` of skellyspecs holds their entries. A copy, so
# that the test runs with no sibling checkout, as in CI. `test_the_copy_of_the_common_codes_is_current` checks it.
COMMON_CODES = {"bad-output", "cameras-busy", "cancelled", "crashed", "gpu-busy", "hung-at-exit", "interrupted", "not-built",
                "not-selected", "over-budget", "raised", "timed-out"}


def _table_codes(text: str, heading: str, where_column: bool) -> set[str]:
    """Give the codes in the first column of the table under `heading` that a check or a cleanup step writes."""
    section = text.split(heading, 1)[1].split("\n#", 1)[0]
    codes: set[str] = set()
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2 or not cells[0].startswith("`"):
            continue
        if where_column and not re.search(r"\b(check|cleanup)\b", cells[1]):
            continue
        codes.update(CODE.findall(cells[0]))
    return codes


def _ep_codes(text: str) -> set[str]:
    """Give the `ep-<code>` codes that `REASON_CODES.md` lists."""
    return set(re.findall(r"`(ep-[a-z0-9-]+)`", text)) - {"ep-code"}


def _jpeg_reasons() -> set[str]:
    """Give the codes of the tuple `REASONS` of `core/decode/certification.py`, read from the source, as the report
    writes them: `-` in place of `_`."""
    tree = ast.parse((PACKAGE / "core" / "decode" / "certification.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(target, "id", None) == "REASONS" for target in node.targets):
            return {element.value.replace("_", "-") for element in node.value.elts}
    raise AssertionError("no REASONS in core/decode/certification.py")


def package_codes() -> set[str]:
    """Give each reason code that this package can write on a check, other than the common codes."""
    text = (PACKAGE / "REASON_CODES.md").read_text(encoding="utf-8")
    codes = (_table_codes(text, "## Codes of this package", True) | _table_codes(text, "### Codes of the certify suite", True)
             | _table_codes(text, "## Reason codes of the JPEG certification", False) | _ep_codes(text))
    codes |= _jpeg_reasons()
    return codes - COMMON_CODES - {"reviewed", "not-installed"}


def test_the_lists_of_codes_agree():
    """The JPEG table of `REASON_CODES.md` and the tuple `REASONS` hold the same codes."""
    text = (PACKAGE / "REASON_CODES.md").read_text(encoding="utf-8")
    assert _table_codes(text, "## Reason codes of the JPEG certification", False) == _jpeg_reasons()


def test_each_code_has_an_entry():
    """The template file has an entry for each code of the package. It needs no sibling checkout."""
    entries = set(tomllib.loads(TEMPLATES.read_text(encoding="utf-8"))["codes"])
    assert sorted(package_codes() - entries) == []


def test_the_copy_of_the_common_codes_is_current():
    """`COMMON_CODES` holds the codes of `common-templates.toml` of the sibling checkout `../skellyspecs`."""
    if not COMMON.is_file():
        pytest.skip("the sibling checkout ../skellyspecs has no common-templates.toml")
    assert set(tomllib.loads(COMMON.read_text(encoding="utf-8"))["codes"]) == COMMON_CODES


def test_the_checker_of_skellyspecs_accepts_the_file(tmp_path):
    """The checker of the sibling checkout `../skellyspecs` finds no error in the file."""
    if not CHECKER.is_file():
        pytest.skip("the sibling checkout ../skellyspecs has no tools/check_certify_templates.py")
    codes = tmp_path / "codes.txt"
    codes.write_text("\n".join(sorted(package_codes())) + "\n", encoding="utf-8")
    run = subprocess.run([sys.executable, str(CHECKER), str(TEMPLATES), "--codes-file", str(codes)],  # noqa: S603 - our own checker
                         capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stdout + run.stderr
