"""The download of single model files, and the removal of downloads (decision 7QKD item 6).

A remove deletes only a file with the place `downloaded`. A file of the user or of the installer is refused. On Windows an open
file does not go: `failed` then gives it with the reason, and each other file goes.
"""
from __future__ import annotations

import contextlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from skellytracker.core.detectors.models import mediapipe_files
from skellytracker.core.detectors.models.download_record import (
    downloaded_files,
    forget_download,
)
from skellytracker.core.detectors.models.artifact_download import download_lock
from skellytracker.core.detectors.models.model_download import (
    ModelDownloadPlan,
    plan_model_download,
)
from skellytracker.core.eps import installer
from skellytracker.core.library.inventory import LibraryProvider, read_library
from skellytracker.core.model_spec import artifacts

IN_USE = "in-use"
NOT_REMOVED = "not-removed"


class LibraryError(ValueError):
    """The change is not possible. The message is a sentence for the user."""


@dataclass(frozen=True)
class RemovalResult:
    removed: tuple[str, ...]
    """The names of the files and the keys of the EPs that are gone."""
    freed_bytes: int
    failed: tuple[tuple[str, str], ...] = ()
    """The name of each one that stays, with `in-use` when an open application uses it, else `not-removed`."""


def plan_file_download(files: Iterable[str], user_root: Path | str | None = None) -> ModelDownloadPlan:
    """The download plan of single model files, by their ids of `read_library`. It uses no network. An unknown id is a `LibraryError`."""
    models, requests, tasks = {file.id: (model, file) for model in read_library(user_root).models for file in model.files}, [], []
    for file_id in dict.fromkeys(files):
        if file_id not in models:
            raise LibraryError(f"{file_id} is not in the list any more.")
        model, file = models[file_id]
        if model.id in mediapipe_files.task_files():
            tasks.append(mediapipe_files.task_files()[model.id])
        elif file.size:
            requests.append((model.id, file.size, file.precision))
    return plan_model_download(requests, user_root, task_files=tasks)


def remove_files(files: Iterable[str], user_root: Path | str | None = None) -> RemovalResult:
    """Delete downloaded model files, by their ids of `read_library`. Raise `LibraryError`, and delete nothing, when one is not a download."""
    known = {file.id: file for model in read_library(user_root).models for file in model.files}
    wanted = []
    for file_id in dict.fromkeys(files):
        file = known.get(file_id)
        if file is None or file.place is None:
            raise LibraryError(f"{file.filename if file else file_id} is not on this computer.")
        if file.place != "downloaded":
            raise LibraryError(f"{file.filename} came with the application, so it stays." if file.place == "bundled"
                               else f"{file.filename} is your own file, so only you can delete it.")
        wanted.append(file)
    return _delete([(file.filename, file.path) for file in wanted])


def remove_pipeline(key: str, user_root: Path | str | None = None) -> RemovalResult:
    """Delete the downloaded model files of a pipeline that no other complete pipeline uses. The pipeline file stays."""
    pipeline = next((item for item in read_library(user_root).pipelines if item.key == key), None)
    if pipeline is None:
        raise LibraryError(f"The pipeline {key} is not on this computer.")
    return remove_files(pipeline.removes, user_root)


def remove_provider(key: str) -> RemovalResult:
    """Delete the pack of a downloaded EP. Raise `LibraryError` when the EP is not a download."""
    provider = next((item for item in read_library().execution_providers if item.key == key), None)
    if provider is None or provider.place != "downloaded":
        raise LibraryError(f"{provider.label if provider else key} is not a download, so it stays.")
    return _delete_provider(provider)


def _delete_provider(provider: LibraryProvider) -> RemovalResult:
    problems = installer.remove(execution_provider=provider.key).failed
    if problems:
        return RemovalResult((), 0, ((provider.label, IN_USE if problems[0][1] == "package-in-use" else NOT_REMOVED),))
    return RemovalResult((provider.key,), provider.disk_bytes)


def delete_all_downloads(user_root: Path | str | None = None) -> RemovalResult:
    """Delete each model file and each EP that skellytracker downloaded, and each partial download.

    The files of the user, the saved pipelines, `sources.yaml` and the bundled files stay.
    """
    result = _delete([(path.name, path) for path in downloaded_files()])
    root = artifacts.download_root()
    for partial in (*root.rglob("*.part"), *root.rglob("*.part.json")) if root.is_dir() else ():
        with contextlib.suppress(OSError):
            partial.unlink()
    removed, failed, freed = list(result.removed), list(result.failed), result.freed_bytes
    for provider in read_library(user_root).execution_providers:
        if provider.place != "downloaded":
            continue
        one = _delete_provider(provider)
        removed += one.removed
        failed += one.failed
        freed += one.freed_bytes
    return RemovalResult(tuple(removed), freed, tuple(failed))


def _delete(files: Iterable[tuple[str, Path]]) -> RemovalResult:
    removed, failed, freed = [], [], 0
    root = artifacts.download_root()
    for name, path in files:
        with download_lock(path):
            try:
                size = path.stat().st_size
                path.unlink()
            except OSError as error:
                failed.append((name, IN_USE if isinstance(error, PermissionError) else NOT_REMOVED))
                continue
        forget_download(path)
        removed.append(name)
        freed += size
        for folder in path.parents:  # the empty folders of the version and of the model
            if folder == root or not folder.is_relative_to(root) or any(folder.iterdir()):
                break
            folder.rmdir()
    return RemovalResult(tuple(removed), freed, tuple(failed))


__all__ = ["LibraryError", "RemovalResult", "delete_all_downloads", "plan_file_download", "remove_files", "remove_pipeline", "remove_provider"]
