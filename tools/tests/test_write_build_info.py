"""Tests of `tools/write_build_info.py`: the build file of a release (decision MY35)."""

import shutil
import subprocess

import pytest

import write_build_info


def git(root, *args: str) -> str:
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *args]
    return subprocess.run(command, cwd=root, check=True, capture_output=True, text=True).stdout.strip()  # noqa: S603


def test_the_build_file_holds_the_commit_only_when_the_tree_is_the_commit(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("no git")
    package = tmp_path / "skellytracker"
    package.mkdir()
    (package / "a.py").write_bytes(b"A = 1\n")
    (tmp_path / ".gitignore").write_bytes(b"_build_info.py\n__pycache__/\n*.onnx\n")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "one")
    (package / "__pycache__").mkdir()
    (package / "__pycache__" / "a.pyc").write_bytes(b"c")
    assert write_build_info.write(tmp_path) == []
    scope: dict = {}
    exec((package / "_build_info.py").read_text(encoding="utf-8"), scope)  # noqa: S102
    assert (scope["COMMIT"], scope["TREE_MODIFIED"]) == (git(tmp_path, "rev-parse", "HEAD"), False)
    assert write_build_info.write(tmp_path) == []  # a second run deletes the older file first
    (package / "m.onnx").write_bytes(b"model")  # an ignored file in the package folder goes into the wheel
    assert write_build_info.main([str(tmp_path)]) == 1 and not (package / "_build_info.py").exists()
    (package / "m.onnx").unlink()
    (package / "a.py").write_bytes(b"A = 2\n")  # a change that the commit does not hold
    assert write_build_info.write(tmp_path) and not (package / "_build_info.py").exists()
