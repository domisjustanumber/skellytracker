"""A Python environment of its own for a program that must stay out of the process of the application, such as a converter (ADR-T6XK).

    make_environment(folder)            # from `pyproject.toml` and `uv.lock` in `folder`, with a Python inside `folder`
    environment_python(folder)          # that Python, also after the folder moved

`uv` makes the environment from the lock file, which has the hash of each package. The computer needs no Python and no git.
"""
from __future__ import annotations

import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from skellytracker.core.eps._download import CancelledError, fetch
from skellytracker.core.eps.catalog import platform_tag
from skellytracker.core.library.results import LibraryError

ENVIRONMENT, PYTHON, SETUP = ".venv", ".python", ".setup"
ENVIRONMENT_FOLDERS = (ENVIRONMENT, PYTHON, SETUP)
"""What `make_environment` writes in the folder."""
UV_URL = "https://github.com/astral-sh/uv/releases/download/0.13.7/"
UV_ARCHIVES = {
    "win_amd64": ("uv-x86_64-pc-windows-msvc.zip", "0cdc5b38fe5a8168ed6a25814f5ba43c21d313dd3187314fccb37b7cec46e021"),
    "macosx_arm64": ("uv-aarch64-apple-darwin.tar.gz", "81b811b57e4624df7ed3aac148e0359100d9962f3d9dce00aec533dc2e086731"),
    "manylinux_x86_64": ("uv-x86_64-unknown-linux-gnu.tar.gz", "c5221ff41b7892bfc223543883600125f6a47fe845093e0f5bdff4f359196d83"),
}
"""For each platform with an environment: the archive of uv 0.13.7, which gets Python and the locked packages."""


def make_environment(folder: Path, *, cancel: Any = None) -> None:
    """Make the environment of `folder` again. An error or a set `cancel` leaves none, so `environment_python` then gives None."""
    if platform_tag() not in UV_ARCHIVES:
        raise LibraryError("This type of computer is not supported.")
    for name in ENVIRONMENT_FOLDERS:
        delete_folder(folder / name)
    setup = folder / SETUP
    setup.mkdir()
    try:
        archive, sha256 = UV_ARCHIVES[platform_tag()]
        shutil.unpack_archive(fetch(UV_URL + archive, sha256, setup / archive, cancel=cancel), setup)
        uv = next(path for path in setup.rglob("uv*") if path.name in ("uv", "uv.exe"))
        run([str(uv), "sync", "--frozen", "--no-dev"], folder, cancel, {
            "UV_CACHE_DIR": str(setup / "cache"), "UV_PYTHON_INSTALL_DIR": str(folder / PYTHON), "UV_PYTHON_PREFERENCE": "only-managed",
            "UV_PYTHON_INSTALL_BIN": "0", "UV_PYTHON_INSTALL_REGISTRY": "0", "UV_NO_CONFIG": "1"})
    except BaseException:
        with contextlib.suppress(OSError):
            delete_folder(folder / ENVIRONMENT)
        raise
    finally:
        with contextlib.suppress(OSError):
            delete_folder(setup)


def environment_python(folder: Path) -> Path | None:
    """The Python of the environment, or None when there is none.

    An environment holds the full path of its base Python. When the folder moved, this function first writes the new path.
    """
    windows = os.name == "nt"
    python, settings = folder / ENVIRONMENT / ("Scripts/python.exe" if windows else "bin/python"), folder / ENVIRONMENT / "pyvenv.cfg"
    # uv also makes a link for each minor version. After a move it can point to the old folder.
    found = (path for path in sorted((folder / PYTHON).glob("*/python.exe" if windows else "*/bin/python3")) if not _is_link(path.parents[0 if windows else 1]))
    base = next(found, None)
    if base is None or not settings.is_file() or not (python.exists() or python.is_symlink()):
        return None
    text = settings.read_text(encoding="utf-8")
    home = re.search(r"(?m)^home = (.*)$", text)
    if home is None or Path(home[1]) != base.parent.absolute():
        if windows:
            # The `python.exe` of uv holds the old path. The one that Python has for its own environments reads `pyvenv.cfg`.
            launchers = base.parent / "Lib/venv/scripts/nt"
            launcher = next((path for name in ("venvlauncher.exe", "python.exe") if (path := launchers / name).is_file()), None)  # Python 3.13, 3.12
            if launcher is None:
                return None
            shutil.copyfile(launcher, python)
        settings.write_text(re.sub(r"(?m)^home = .*$", lambda _: f"home = {base.parent.absolute()}", text), encoding="utf-8")
        if not windows:
            python.unlink()
            python.symlink_to(base.absolute())
    return python


def _is_link(folder: Path) -> bool:
    return folder.is_symlink() or folder.is_junction()


def delete_folder(folder: Path) -> None:
    if folder.exists():
        # The packages have long paths, and this prefix lifts the limit of Windows.
        shutil.rmtree(f"\\\\?\\{folder.absolute()}" if os.name == "nt" else folder)


@contextlib.contextmanager
def system_dll_search() -> Iterator[None]:
    """On Windows, a program that a frozen application starts also searches the DLL folder of the application. Not in this block."""
    folder = getattr(sys, "_MEIPASS", None) if sys.platform == "win32" else None
    if folder is None:
        yield
        return
    import ctypes

    ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        yield
    finally:
        ctypes.windll.kernel32.SetDllDirectoryW(str(folder))


def run(command: list[str], folder: Path, cancel: Any, environment: Mapping[str, str] | None = None) -> str:
    """Run a program in `folder` and return its output. An error that the program writes for the user is a `LibraryError` with its sentence."""
    # A setting of the user for another program can break this one: with UV_PROJECT_ENVIRONMENT, `uv sync` changes that environment.
    clean = {name: value for name, value in os.environ.items()
             if not name.upper().startswith(("UV_", "PYTHON")) and name.upper() not in ("VIRTUAL_ENV", "MPLBACKEND")}
    clean |= {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONNOUSERSITE": "1", **(environment or {})}
    if sys.platform == "linux":  # a frozen application puts its own libraries first
        original = clean.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is not None:
            clean["LD_LIBRARY_PATH"] = original
        elif getattr(sys, "frozen", False):
            clean.pop("LD_LIBRARY_PATH", None)
    # Files, not pipes: a full pipe stops the program, and this loop reads nothing until the end.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        with system_dll_search():
            process = subprocess.Popen(  # noqa: S603 - no shell
                command, cwd=folder, env=clean, stdin=subprocess.DEVNULL, stdout=output, stderr=errors,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            while process.poll() is None:
                if cancel is not None and cancel.is_set():
                    raise CancelledError(folder.name)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.wait(0.2)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        output.seek(0)
        errors.seek(0)
        text, problems = (stream.read().decode("utf-8", "replace").strip() for stream in (output, errors))
    if process.returncode:
        lines = problems.splitlines()
        if lines and lines[-1].startswith("error: "):
            raise LibraryError(lines[-1].removeprefix("error: "))
        raise RuntimeError(f"{Path(command[0]).stem} failed: {problems[-2000:]}")
    return text


__all__ = ["ENVIRONMENT_FOLDERS", "delete_folder", "environment_python", "make_environment"]
