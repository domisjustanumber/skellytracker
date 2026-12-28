"""A downloads folder where a test puts small files in the place of the real model files."""
from pathlib import Path

import pytest

from skellytracker.core.detectors.models import catalog, mediapipe_files
from skellytracker.core.detectors.models.catalog import USER_ROOT_VARIABLE
from skellytracker.core.detectors.models.download_record import record_download
from skellytracker.core.downloads_folder import DOWNLOADS_VARIABLE, use_downloads_folder
from skellytracker.core.eps import store
from skellytracker.core.library import Library, LibraryPipeline, read_library
from skellytracker.core.model_spec import artifacts

STANDARD = "yolox-rtmw-wholebody@skellytracker"
HIGH_RES = "yolox-rtmw-wholebody-high-res@skellytracker"
HOLISTIC = "mediapipe-holistic-tasks@skellytracker"
YOLOX = "yolox-person@openmmlab-exporter==1.1.1-alpha.1"
RTMW = "rtmw-wholebody133@openmmlab-exporter==1.1.1-alpha.1"


@pytest.fixture
def downloads(tmp_path, monkeypatch, no_package_models) -> Path:
    for name in (DOWNLOADS_VARIABLE, store.STORE_VARIABLE, artifacts.BUNDLE_VARIABLE, store.BUNDLE_VARIABLE, USER_ROOT_VARIABLE):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv(artifacts.CACHE_VARIABLE, "")
    monkeypatch.setattr(artifacts, "default_hash_cache_path", lambda: tmp_path / "cache" / "hash-cache.json")
    monkeypatch.setattr(mediapipe_files, "CACHE_DIR", tmp_path / "mediapipe")
    monkeypatch.setattr(catalog, "check_artifact_hash", lambda *_: None)  # the small files do not have the hash of the sidecar
    use_downloads_folder(tmp_path / "downloads")
    return tmp_path / "downloads"


def pipeline(library: Library, key: str) -> LibraryPipeline:
    return next(item for item in library.pipelines if item.key == key)


def files(library: Library) -> dict:
    return {file.id: file for model in library.models for file in model.files}


def put(ids, *, downloaded: bool = True, content: bytes = b"model") -> None:
    """Write a small file in the place of each model file, as a download or as the user does."""
    known = files(read_library())
    for file in ids:
        path = known[file].path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        if downloaded:
            record_download(path)
