"""The Python environment of a program outside the process,: its install, a folder that moved, and a run (ADR-T6XK)."""
import io
import os
import sys
import tarfile
import threading
import time
import venv
import zipfile
from pathlib import Path

import pytest

from skellytracker.core.eps._download import CancelledError
from skellytracker.core.library import environment, environment_python, make_environment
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


@pytest.mark.parametrize("archive", ["uv-x86_64-pc-windows-msvc.zip", "uv-x86_64-unknown-linux-gnu.tar.gz"])
def test_an_install_runs_uv_from_its_archive_and_keeps_no_setup_files(tmp_path, monkeypatch, archive):
    def fetch(url, sha256, target, cancel=None):
        if archive.endswith(".zip"):
            with zipfile.ZipFile(target, "w") as opened:
                opened.writestr("uvx.exe", b"other")
                opened.writestr("uv.exe", b"uv")
        else:
            with tarfile.open(target, "w:gz") as opened:
                info = tarfile.TarInfo(archive.removesuffix(".tar.gz") + "/uv")
                info.size = 2
                opened.addfile(info, io.BytesIO(b"uv"))
        return target

    def sync(command, folder, cancel, given):
        calls.append(command[1:])
        assert Path(command[0]).read_bytes() == b"uv"

    calls = []
    monkeypatch.setattr(environment, "platform_tag", lambda: "this")
    monkeypatch.setattr(environment, "fetch", fetch)
    monkeypatch.setitem(environment.UV_ARCHIVES, "this", (archive, "0" * 64))
    monkeypatch.setattr(environment, "run", sync)
    make_environment(tmp_path)
    assert calls == [["sync", "--frozen", "--no-dev"]] and not (tmp_path / environment.SETUP).exists()


def test_a_program_gives_its_sentence_and_stops_at_a_cancel(tmp_path, monkeypatch):
    # `uv sync` would change the environment of the user, and Matplotlib would not start.
    for name in ("PYTHONPATH", "PYTHONSAFEPATH", "UV_PROJECT_ENVIRONMENT", "MPLBACKEND", "VIRTUAL_ENV"):
        monkeypatch.setenv(name, "of the user")

    def python(code, cancel=None):
        return run([sys.executable, "-c", code], tmp_path, cancel)

    assert python("import os; print([name for name, value in os.environ.items() if value == 'of the user'], 'é')") == "[] é"
    with pytest.raises(LibraryError, match="^No model here.$"):
        python("import sys; print('a warning', file=sys.stderr); sys.exit('error: No model here.')")
    with pytest.raises(RuntimeError, match="ZeroDivisionError"):
        python("1/0")
    cancel, start = threading.Event(), time.monotonic()
    threading.Timer(0.5, cancel.set).start()
    with pytest.raises(CancelledError):
        python("import time; time.sleep(60)", cancel)
    assert time.monotonic() - start < 20
