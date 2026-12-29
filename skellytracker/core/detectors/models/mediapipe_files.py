"""The task files of MediaPipe: their facts, their place and their download (decision 7QKD item 2). It imports no `mediapipe`.

The facts are in `mediapipe` of `core/model_zoo/model_sources.yaml`. A file is in `mediapipe/` of the bundled folder of an
application (`artifacts.bundled_root()`), else in `task_folder()`. A download checks the SHA-256. A file that is present
stays in use after a release has a new hash, so a computer with no network still tracks.
"""
from __future__ import annotations

import functools
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from filelock import FileLock

from skellytracker.core.detectors.models.sources import PROJECT_SOURCES_FILE
from skellytracker.core.downloads_folder import MODELS, downloads_folder
from skellytracker.core.model_spec import artifacts

FOLDER = "mediapipe"
CACHE_DIR = Path.home() / ".freemocap" / "skellytracker-models"
"""The place with no downloads folder of an application."""


@dataclass(frozen=True)
class TaskFile:
    """One task file. `key` is its name in `model_sources.yaml`."""

    key: str
    name: str
    url: str
    bytes: int
    sha256: str
    license: str

    @property
    def filename(self) -> str:
        return filename_from_url(self.url)


def filename_from_url(url: str) -> str:
    url_hash = hashlib.sha256(url.encode()).hexdigest()[:8]
    return f"{url_hash}_{url.rsplit('/', maxsplit=1)[-1]}"


@functools.cache
def task_files() -> dict[str, TaskFile]:
    """Each task file by its key."""
    rows = yaml.safe_load(PROJECT_SOURCES_FILE.read_text(encoding="utf-8"))["mediapipe"]
    return {key: TaskFile(key, **row) for key, row in rows.items()}


def node_task_file(params: Any) -> TaskFile:
    """The task file of a node `mediapipe_tasks`, from its params."""
    return task_files()[f"mediapipe-pose-{params.size}" if params.variant == "body" else f"mediapipe-{params.variant}"]


def task_folder() -> Path:
    """The folder that a download writes: `models/mediapipe/` of the downloads folder of an application, else `CACHE_DIR`."""
    models = downloads_folder(MODELS)
    return CACHE_DIR if models is None else models / FOLDER


def task_path(task: TaskFile) -> Path:
    """The file of a task: the bundled one, else the place of its download. It can be absent."""
    return artifacts.bundled_path(FOLDER, task.filename) or task_folder() / task.filename


def ensure_task_file(task: TaskFile, *, opener: Any = None) -> Path:
    """Return the file of a task. Download it when it is absent, and raise `ArtifactDownloadError` when that fails."""
    path = task_path(task)
    if path.is_file():
        return path
    from skellytracker.core.detectors.models.artifact_download import download_artifact
    from skellytracker.core.model_spec.model import ArtifactSpec

    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(f"{path}.lock", timeout=300):
        if not path.is_file():
            spec = ArtifactSpec(filename=task.filename, sha256=task.sha256, url=task.url, url_sha256=task.sha256)
            download_artifact(spec, path, opener=opener)
    return path


__all__ = ["TaskFile", "ensure_task_file", "filename_from_url", "node_task_file", "task_files", "task_folder", "task_path"]
