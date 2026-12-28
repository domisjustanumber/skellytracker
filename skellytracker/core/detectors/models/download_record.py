"""Which files of the download folder skellytracker downloaded (decision 7QKD item 6). It uses no network.

`models/` of an application also holds the models that the user added, so a folder does not tell whose file it is.
`<download root>/.downloads.json` gives the size of each file that a download wrote, by its path. A file with another
size is not that file. The download folder in the user cache folder holds only downloads, so it needs no record.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from filelock import FileLock

from skellytracker.core.detectors.models import mediapipe_files
from skellytracker.core.model_spec import artifacts

RECORD_FILE = ".downloads.json"


def _read(root: Path) -> dict[str, int]:
    try:
        files = json.loads((root / RECORD_FILE).read_text(encoding="utf-8"))["files"]
        return {str(path): int(size) for path, size in files.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _change(add: Path | None = None, remove: Path | None = None) -> None:
    root = artifacts.download_root()
    path = add or remove
    if path is None or not path.is_relative_to(root):
        return
    root.mkdir(parents=True, exist_ok=True)
    with FileLock(root / f"{RECORD_FILE}.lock"):
        files, name = _read(root), path.relative_to(root).as_posix()
        files.pop(name, None)
        if add is not None:
            files[name] = add.stat().st_size
        handle, temporary = tempfile.mkstemp(dir=root, suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump({"version": 1, "files": files}, stream, indent=1)
        os.replace(temporary, root / RECORD_FILE)


def record_download(path: Path) -> None:
    """Remember that a download wrote `path`."""
    _change(add=path)


def forget_download(path: Path) -> None:
    _change(remove=path)


def downloaded_files() -> dict[Path, int]:
    """Each present file that skellytracker downloaded, with its size."""
    from skellytracker.core.detectors.models.catalog import resolve_user_root

    root, tasks = artifacts.download_root(), mediapipe_files.task_folder()
    found = {}
    if root == resolve_user_root():
        for name, size in _read(root).items():
            path = root / name
            if path.is_file() and path.stat().st_size == size:
                found[path] = size
    else:
        found = {path: path.stat().st_size for path in root.rglob("*.onnx") if path.is_file()} if root.is_dir() else {}
    if not tasks.is_relative_to(root) and tasks.is_dir():
        found |= {path: path.stat().st_size for path in tasks.glob("*.task") if path.is_file()}
    return found


__all__ = ["downloaded_files", "forget_download", "record_download"]
