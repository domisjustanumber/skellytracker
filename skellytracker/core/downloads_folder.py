"""The one folder of an application for everything that skellytracker downloads (ADR-7QKD).

    use_downloads_folder("C:/Users/me/freemocap_data/downloads")   # one time, at the start of the application

    <downloads>/execution_providers/   the EP store (`eps/store.py`)
    <downloads>/models/                the downloaded model files, and the sidecars that the user adds
    <downloads>/pipelines/             the pipeline files of the user
    <downloads>/sources/<name>/        the `.yaml` files of each online repository
    <downloads>/sources.yaml           the sources of the user (`detectors/sources.py`)
    <downloads>/deeplabcut_converter/  the converter for DeepLabCut projects (`library/deeplabcut_converter.py`)

With no such folder, each part stays in its own place in the data folder and the cache folder of the user. The
variable of one part, for example `SKELLYTRACKER_EP_STORE`, goes before this folder. The caches stay in the cache
folder: an application can lose them, and a user has no reason to open them.
"""
from __future__ import annotations

import os
from pathlib import Path

DOWNLOADS_VARIABLE = "SKELLYTRACKER_DOWNLOADS_DIR"
EXECUTION_PROVIDERS = "execution_providers"
MODELS = "models"
PIPELINES = "pipelines"


def use_downloads_folder(path: str | os.PathLike) -> None:
    """Keep each download below `path`. An application calls it one time at its start, before each other call.

    It sets `SKELLYTRACKER_DOWNLOADS_DIR` of this process, so each child process gets the folder too.
    """
    os.environ[DOWNLOADS_VARIABLE] = str(Path(path).absolute())


def downloads_folder(part: str | None = None) -> Path | None:
    """The folder of `use_downloads_folder`, or one part of it. `None` when the application gave no folder."""
    folder = os.environ.get(DOWNLOADS_VARIABLE)
    if not folder:
        return None
    return Path(folder) if part is None else Path(folder) / part


__all__ = ["DOWNLOADS_VARIABLE", "downloads_folder", "use_downloads_folder"]
