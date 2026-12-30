"""The Python environment of a program outside the process, after its folder moved (ADR-T6XK). The install itself has its test in `test_deeplabcut.py`."""
import os
import sys
import venv
from pathlib import Path

import pytest

from skellytracker.core.library import environment_python
from skellytracker.core.library.environment import run
from skellytracker.core.library.results import LibraryError

WINDOWS = os.name == "nt"


@pytest.mark.parametrize("launcher_name", ["venvlauncher.exe", "python.exe"])
def test_a_folder_that_moved_gets_the_new_path_of_its_python(tmp_path, launcher_name):
    old = tmp_path / "old"
    base = old / ".python" / "cpython" / ("python.exe" if WINDOWS else "bin/python3")
    base.parent.mkdir(parents=True)
    base.write_bytes(b"")
    launcher = base.parent / "Lib/venv/scripts/nt" / launcher_name
    launcher.parent.mkdir(parents=True)
    launcher.write_bytes(b"reads pyvenv.cfg")
    assert environment_python(old) is None
    venv.create(old / ".venv", with_pip=False, symlinks=not WINDOWS)
    new = tmp_path / "a new place"
    old.rename(new)
    python = environment_python(new)
    settings = (new / ".venv/pyvenv.cfg").read_text(encoding="utf-8")
    moved = new / base.relative_to(old)
    assert f"home = {moved.parent}\n" in settings and "version = " in settings
    assert python == new / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    assert python.read_bytes() == b"reads pyvenv.cfg" if WINDOWS else python.readlink() == moved
    before = (new / ".venv/pyvenv.cfg").stat().st_mtime_ns
    assert environment_python(new) == python and (new / ".venv/pyvenv.cfg").stat().st_mtime_ns == before


def test_a_program_gives_its_output_or_its_sentence_for_the_user(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "of the application")
    script = "import os, sys; print(os.getcwd(), os.environ.get('PYTHONPATH')); sys.exit(sys.argv[1] if len(sys.argv) > 1 else 0)"
    assert run([sys.executable, "-c", script], tmp_path, None) == f"{Path(os.path.realpath(tmp_path))} None"
    with pytest.raises(LibraryError, match=r"^no space$"):
        run([sys.executable, "-c", script, "error: no space"], tmp_path, None)
    with pytest.raises(RuntimeError, match="failed: another text"):
        run([sys.executable, "-c", script, "another text"], tmp_path, None)
