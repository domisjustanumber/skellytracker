"""The converter for DeepLabCut (DLC) projects: its download, its removal and its start (ADR-5M3Z).

It is the folder `converter/` of the repository DeepLabCut-Exporter at a fixed commit. DLC and PyTorch are only in its own Python
environment, so skellytracker never imports them. `uv` makes that environment from the lock file, which has the hash of each package.
"""
from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skellytracker.core.downloads_folder import downloads_folder
from skellytracker.core.eps._download import fetch, file_lock
from skellytracker.core.eps.catalog import platform_tag
from skellytracker.core.library.environment import (
    UV_ARCHIVES,
    delete_folder,
    make_environment,
    run,
)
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
    reason = None if platform_tag() in UV_ARCHIVES else "The DeepLabCut converter does not run on this type of computer."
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
        delete_folder(folder)  # an older converter, or an install that stopped
        folder.mkdir()
        for name, sha256 in _CONVERTER_FILES.items():
            fetch(_CONVERTER_URL + name, sha256, folder / name, cancel=cancel)
        progress("install")
        make_environment(folder, cancel=cancel)
        _marker().write_text(_installed_text(), encoding="utf-8")


def _lock_path() -> Path:
    return converter_folder().with_name(CONVERTER_FOLDER + ".lock")


def remove_converter() -> RemovalResult:
    """Delete the converter. The imported models stay."""
    folder = converter_folder()
    with file_lock(_lock_path()):
        if not folder.exists():
            raise LibraryError("The DeepLabCut converter is not on this computer.")
        _marker().unlink(missing_ok=True)  # a remove that stops leaves no converter that looks complete
        try:
            delete_folder(folder)
        except OSError:
            return RemovalResult((), 0, (("DeepLabCut converter", IN_USE),))
    return RemovalResult((CONVERTER_FOLDER,), DISK_BYTES)


def run_converter(script: str, *arguments: str, cancel: Any = None) -> str:
    """Run a script of the converter and return its output. Its errors for the user are a `LibraryError`."""
    if not _is_installed():
        raise LibraryError("Download the DeepLabCut converter first.")
    with file_lock(_lock_path(), cancel):  # no removal during the run
        return run([str(_python()), script, *arguments], converter_folder(), cancel)


__all__ = ["CONVERTER_FOLDER", "ConverterStatus", "converter_folder", "converter_status", "install_converter", "remove_converter", "run_converter"]
