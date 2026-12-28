"""The converter for DeepLabCut (DLC) projects: its download, its removal and its start (ADR-5M3Z).

It is the folder `converter/` of the repository DeepLabCut-Exporter at a fixed commit. DLC and PyTorch are only in its own Python
environment, so skellytracker never imports them. `uv` makes that environment from the lock file, which has the hash of each package.
"""
from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skellytracker.core.downloads_folder import downloads_folder
from skellytracker.core.eps._download import CancelledError, fetch, file_lock
from skellytracker.core.eps.catalog import platform_tag
from skellytracker.core.library.results import IN_USE, LibraryError, RemovalResult
from skellytracker.core.model_spec import artifacts

CONVERTER_FOLDER = "deeplabcut_converter"
CONVERTER_COMMIT = "0a18fc2be6ea374a62e84baab03fd1c36fbfc25f"
_CONVERTER_URL = f"https://raw.githubusercontent.com/domisjustanumber/DeepLabCut-Exporter/{CONVERTER_COMMIT}/converter/"
_CONVERTER_FILES = {
    ".python-version": "57de572f10b591d6dcd9e25db9f59db260aa11f7afa3d6a4ddec4f00bb5f8838",
    "convert.py": "7de35aa8cea19031ae612050e99cf7d48fcb0bdd72f0a5a514d3fe8a7e0d8c08",
    "project.py": "acc0629dc51f11ef2bb13ee46e0000090f28f87720a09572c1ab1419f7232aaa",
    "pyproject.toml": "68e1318351ab83251632e35f1c9feb0cecdda2a1266e000f35970a7494eb65aa",
    "uv.lock": "f8bed71b7c5cd3b28145e0c2a749b00229d3d8e692e6d941f86e2826aeff0e7c",
}
_UV_URL = "https://github.com/astral-sh/uv/releases/download/0.13.7/"
_UV_ARCHIVES = {
    "win_amd64": ("uv-x86_64-pc-windows-msvc.zip", "0cdc5b38fe5a8168ed6a25814f5ba43c21d313dd3187314fccb37b7cec46e021"),
    "macosx_arm64": ("uv-aarch64-apple-darwin.tar.gz", "81b811b57e4624df7ed3aac148e0359100d9962f3d9dce00aec533dc2e086731"),
    "manylinux_x86_64": ("uv-x86_64-unknown-linux-gnu.tar.gz", "c5221ff41b7892bfc223543883600125f6a47fe845093e0f5bdff4f359196d83"),
}
"""For each platform that PyTorch supports: the archive of uv 0.13.7, which gets Python and the locked packages."""
DOWNLOAD_BYTES, DISK_BYTES = 350_000_000, 1_400_000_000
"""About. The packages differ between the platforms."""


@dataclass(frozen=True)
class ConverterStatus:
    installed: bool
    reason: str | None
    """Why this computer cannot run the converter."""
    download_bytes: int
    disk_bytes: int


def converter_folder() -> Path:
    """`deeplabcut_converter/` beside the other downloads of an application, else in the cache folder of skellytracker."""
    return downloads_folder(CONVERTER_FOLDER) or artifacts.download_root().parent / CONVERTER_FOLDER


def _python() -> Path:
    return converter_folder() / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _marker() -> Path:
    """The file that tells that the install is complete. The install writes it last."""
    return converter_folder() / "installed.txt"


def _installed_text() -> str:
    """The commit, and the folder: the Python environment does not run after its folder moves."""
    return f"{CONVERTER_COMMIT}\n{converter_folder().absolute()}\n"


def _is_installed() -> bool:
    return _python().is_file() and _marker().is_file() and _marker().read_text(encoding="utf-8") == _installed_text()


def converter_status() -> ConverterStatus:
    reason = None if platform_tag() in _UV_ARCHIVES else "The DeepLabCut converter does not run on this type of computer."
    return ConverterStatus(_is_installed(), reason, DOWNLOAD_BYTES, DISK_BYTES)


def install_converter(*, progress: Callable[[str], None] = lambda phase: None, cancel: Any = None) -> None:
    """Download the converter with its Python packages. `progress` gets the phases `download` and `install`. A set `cancel` stops it with `CancelledError`."""
    if (reason := converter_status().reason) is not None:
        raise LibraryError(reason)
    folder = converter_folder()
    folder.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(_lock_path(), cancel):
        if _is_installed():
            return
        progress("download")
        _delete_folder(folder)  # an older converter, or an install that stopped
        folder.mkdir()
        setup = folder / "setup"
        setup.mkdir()
        try:
            for name, sha256 in _CONVERTER_FILES.items():
                fetch(_CONVERTER_URL + name, sha256, folder / name, cancel=cancel)
            archive_name, sha256 = _UV_ARCHIVES[platform_tag()]
            shutil.unpack_archive(fetch(_UV_URL + archive_name, sha256, setup / archive_name, cancel=cancel), setup)
            uv = next(path for path in setup.rglob("uv*") if path.name in ("uv", "uv.exe"))
            progress("install")
            _run([str(uv), "sync", "--frozen", "--no-dev"], cancel, {
                "UV_CACHE_DIR": str(setup / "cache"), "UV_PYTHON_INSTALL_DIR": str(folder / "python"), "UV_PYTHON_PREFERENCE": "only-managed",
                "UV_PYTHON_INSTALL_BIN": "0", "UV_PYTHON_INSTALL_REGISTRY": "0", "UV_NO_CONFIG": "1"})
        finally:
            with contextlib.suppress(OSError):
                _delete_folder(setup)
        _marker().write_text(_installed_text(), encoding="utf-8")


def _lock_path() -> Path:
    return converter_folder().with_name(CONVERTER_FOLDER + ".lock")


def _delete_folder(folder: Path) -> None:
    if folder.exists():
        # The packages have long paths, and this prefix lifts the limit of Windows.
        shutil.rmtree(f"\\\\?\\{folder.absolute()}" if os.name == "nt" else folder)


def remove_converter() -> RemovalResult:
    """Delete the converter. The imported models stay."""
    folder = converter_folder()
    with file_lock(_lock_path()):
        if not folder.exists():
            raise LibraryError("The DeepLabCut converter is not on this computer.")
        _marker().unlink(missing_ok=True)  # a remove that stops leaves no converter that looks complete
        try:
            _delete_folder(folder)
        except OSError:
            return RemovalResult((), 0, (("DeepLabCut converter", IN_USE),))
    return RemovalResult((CONVERTER_FOLDER,), DISK_BYTES)


def run_converter(script: str, *arguments: str, cancel: Any = None) -> str:
    """Run a script of the converter and return its output. Its errors for the user are a `LibraryError`."""
    if not _is_installed():
        raise LibraryError("Download the DeepLabCut converter first.")
    with file_lock(_lock_path(), cancel):  # no removal during the run
        return _run([str(_python()), script, *arguments], cancel)


@contextlib.contextmanager
def _system_dll_search() -> Iterator[None]:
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


def _run(command: list[str], cancel: Any, environment: Mapping[str, str] | None = None) -> str:
    """Run a program of the converter and return its output. An error of the converter is a `LibraryError` with its sentence."""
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
        with _system_dll_search():
            process = subprocess.Popen(  # noqa: S603 - the program of the converter, with no shell
                command, cwd=converter_folder(), env=clean, stdin=subprocess.DEVNULL, stdout=output, stderr=errors,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            while process.poll() is None:
                if cancel is not None and cancel.is_set():
                    raise CancelledError(CONVERTER_FOLDER)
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
        raise RuntimeError(f"The DeepLabCut converter failed: {problems[-2000:]}")
    return text


__all__ = ["CONVERTER_FOLDER", "ConverterStatus", "converter_folder", "converter_status", "install_converter", "remove_converter", "run_converter"]
