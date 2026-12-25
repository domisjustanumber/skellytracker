"""The pin of the sibling checkout `../skellyspecs`: the tool `tools/skellyspecs_pin.py` (decision 2DJ8).

The tool tests use temporary git repositories. The last test checks the real sibling checkout of
this repository: the doc tests read the specs there, so a missing checkout or a checkout without
the pinned commit must fail here with the command that repairs it.
"""

import shutil
import subprocess
from pathlib import Path

import pytest
import skellyspecs_pin as sp

GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(GIT is None, reason="git is not on the PATH")


def git(folder: Path, *args: str) -> str:
    done = subprocess.run([GIT, "-C", str(folder), *args], capture_output=True, text=True, check=True)  # noqa: S603
    return done.stdout.strip()


def commit(folder: Path, name: str) -> str:
    (folder / name).write_text(name, encoding="utf-8")
    git(folder, "add", name)
    git(folder, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "--quiet", "--no-verify", "-m", name)
    return git(folder, "rev-parse", "HEAD")


@pytest.fixture
def repos(tmp_path: Path) -> tuple[Path, Path, str, str]:
    """A source repository with two commits, and a folder `work/skellytracker` whose pyproject.toml pins the first."""
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "--quiet")
    first, second = commit(source, "a"), commit(source, "b")
    root = tmp_path / "work" / "skellytracker"
    root.mkdir(parents=True)
    (root / "pyproject.toml").write_text(f'[tool.skellyspecs]\nrepository = "{source.as_posix()}"\ncommit = "{first}"\n', encoding="utf-8")
    return root, source, first, second


def test_a_missing_checkout_is_a_problem_that_names_the_command(repos) -> None:
    root, _, _, _ = repos
    assert "skellyspecs_pin.py checkout" in sp.problems(root)[0]


def test_checkout_clones_at_the_pin_and_never_changes_a_checkout_that_exists(repos) -> None:
    root, _, first, second = repos
    assert first in sp.checkout(root)
    sibling = root.parent / "skellyspecs"
    assert git(sibling, "rev-parse", "HEAD") == first
    assert sp.problems(root, exact=True) == []
    git(sibling, "checkout", "--quiet", "--detach", second)
    assert "not changed" in sp.checkout(root)
    assert git(sibling, "rev-parse", "HEAD") == second
    assert sp.problems(root) == []  # the checkout holds the pinned commit
    assert first in sp.problems(root, exact=True)[0]  # but its HEAD is a different commit


def test_a_checkout_without_the_pinned_commit_is_a_problem(repos, tmp_path: Path) -> None:
    root, _, _, _ = repos
    other = root.parent / "skellyspecs"
    other.mkdir()
    git(other, "init", "--quiet")
    commit(other, "c")
    assert "does not have the pinned commit" in sp.problems(root)[0]


@pytest.mark.parametrize("table", ["", 'repository = "x"\ncommit = "abc"\n'])
def test_a_pin_without_a_repository_and_a_full_sha_stops_the_tool(tmp_path: Path, table: str) -> None:
    (tmp_path / "pyproject.toml").write_text("[tool.skellyspecs]\n" + table, encoding="utf-8")
    with pytest.raises(SystemExit):
        sp.pin(tmp_path)


def test_the_sibling_checkout_of_this_repository_holds_the_pinned_commit() -> None:
    assert sp.problems() == []


def test_the_spec_tools_come_after_the_tools_of_this_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    own = str(Path(sp.__file__).parent)
    monkeypatch.setattr(sp.sys, "path", [own])
    sp.use_spec_tools("tests")
    sp.use_spec_tools("tests")  # a second call adds nothing
    assert sp.sys.path == [own, str(sp.SPECS / "tools"), str(sp.SPECS / "tools" / "tests")]
