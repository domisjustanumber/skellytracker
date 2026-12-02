"""The citation markers and the two bibliography files of this repository (`CITATIONS.md`).

`references.bib` holds the sources of a published or decided thing. `research/references.bib` holds
the sources of research-only work. A file under `research/` can cite an entry of each file. Each
other file can cite only an entry of `references.bib`.

`tools/check_references.py` and `tools/test_references.py` are the files of upstream, unchanged.
This file runs the upstream tests, and it checks the tracked files of this repository with the
upstream parser. The upstream tool walks the file system, so it also reads `plans/` and `intakes/`,
and it skips each folder named `evidence`. These tests read the files of `git ls-files`.

The rules that these tests add to the upstream rules:

- A key is in one of the two bibliography files only.
- A file outside `research/` cites no entry of `research/references.bib`.
- An entry that a file under `decisions/` cites, and whose URL is on `github.com` or
  `raw.githubusercontent.com`, must pin a full 40-character SHA.
- A marker group must close on its line. The upstream pattern does not find a group that goes
  across a line end.
"""

import re
import shutil
import subprocess
from pathlib import Path

import check_references as cr
from test_references import ReferencesTests  # noqa: F401  pytest runs the 8 upstream tests from here

ROOT = Path(__file__).resolve().parents[2]
PINNED = re.compile(r"^https://(github\.com/[^/]+/[^/]+/(blob|tree|commit)|raw\.githubusercontent\.com/[^/]+/[^/]+)/[0-9a-f]{40}(/|$)")
GITHUB = re.compile(r"^https://(github\.com|raw\.githubusercontent\.com)/")
OPEN_GROUP = re.compile(r"\[\s*-?@[A-Za-z][^\[\]\n]*$", re.MULTILINE)


def tracked_texts() -> dict[str, str]:
    """Return the text of each tracked file that the upstream tool reads, without its own two files."""
    names = subprocess.run([shutil.which("git"), "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True).stdout  # noqa: S603
    texts = {}
    for name in filter(None, names.decode("utf-8").split("\0")):
        path = ROOT / name
        if path.suffix in cr.EXTENSIONS and path.name not in ("test_references.py", "test_references_repo.py") and path.is_file():
            texts[name] = path.read_text(encoding="utf-8", errors="replace")
    return texts


def decided() -> dict[str, dict[str, str]]:
    return cr.parse_bib((ROOT / "references.bib").read_text(encoding="utf-8"))


def research() -> dict[str, dict[str, str]]:
    return cr.parse_bib((ROOT / "research" / "references.bib").read_text(encoding="utf-8"))


def test_the_two_bibliography_files_are_valid_and_share_no_key() -> None:
    assert cr.validate_entries(decided()) == []
    assert cr.validate_entries(research()) == []
    assert sorted(set(decided()) & set(research())) == []


def test_each_marker_names_an_entry_that_its_file_can_cite_and_closes_on_its_line() -> None:
    problems = []
    for name, text in tracked_texts().items():
        allowed = set(decided()) | (set(research()) if name.startswith("research/") else set())
        for key in sorted(cr.citation_keys(text) - allowed):
            where = "an entry of research/references.bib, which only a research note can cite" if key in research() else "no entry"
            problems.append(f"{name}: the citation {key} names {where}")
        problems += [f"{name}: a marker group does not close on its line: {found[:60]}" for found in OPEN_GROUP.findall(text)]
    assert problems == []


def test_a_github_source_that_a_decision_cites_pins_a_full_sha() -> None:
    entries = decided()
    problems = []
    for name, text in tracked_texts().items():
        if not name.startswith("decisions/"):
            continue
        for key in sorted(cr.citation_keys(text) & set(entries)):
            url = entries[key]["url"]
            if GITHUB.match(url) and not PINNED.match(url):
                problems.append(f"{name}: the entry {key} has a GitHub URL with no full SHA: {url}")
    assert problems == []
