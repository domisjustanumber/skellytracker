"""The task files of MediaPipe: their place, the hash check and the plan of a pipeline (decision 7QKD item 2), with no network."""
import hashlib
from dataclasses import replace

import pytest

from skellytracker.core.detectors import (
    ArtifactDownloadError,
    download_models,
)
from skellytracker.core.detectors.models import artifact_download as download
from skellytracker.core.detectors.models import mediapipe_files
from skellytracker.core.downloads_folder import DOWNLOADS_VARIABLE, use_downloads_folder
from skellytracker.core.model_spec import artifacts
from skellytracker.core.pipelines import load_pipeline, plan_pipeline_download
from skellytracker.tests.detectors.test_generic_download import fake_fetch, zipped

DATA = zipped({"hand_detector.tflite": b"one", "hand_landmarks_detector.tflite": b"two"})  # a task file is a zip archive
TASK = replace(mediapipe_files.task_files()["mediapipe-hand"], bytes=len(DATA), sha256=hashlib.sha256(DATA).hexdigest())


@pytest.fixture(autouse=True)
def _folders(tmp_path, monkeypatch):
    monkeypatch.setenv(artifacts.BUNDLE_VARIABLE, str(tmp_path / "bundled"))
    monkeypatch.setenv(artifacts.CACHE_VARIABLE, "")
    monkeypatch.setenv(DOWNLOADS_VARIABLE, "")
    monkeypatch.setattr(mediapipe_files, "CACHE_DIR", tmp_path / "cache")


def test_a_bundled_file_goes_before_the_download_folder(tmp_path):
    assert mediapipe_files.task_path(TASK) == tmp_path / "cache" / TASK.filename
    bundled = tmp_path / "bundled" / "mediapipe" / TASK.filename
    bundled.parent.mkdir(parents=True)
    bundled.write_bytes(b"bundled")
    assert mediapipe_files.ensure_task_file(TASK) == bundled


def test_the_first_use_downloads_the_file_as_it_is_and_a_later_use_does_not(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(download, "fetch", fake_fetch(DATA, calls))
    path = mediapipe_files.ensure_task_file(TASK)
    assert path.read_bytes() == DATA and calls == [TASK.url]
    # A release with a new hash keeps the file that is present: a computer with no network still tracks.
    assert mediapipe_files.ensure_task_file(replace(TASK, sha256="0" * 64)) == path and len(calls) == 1


def test_a_file_that_google_replaced_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(download, "fetch", fake_fetch(b"a new file at the same address"))
    with pytest.raises(ArtifactDownloadError) as error:
        mediapipe_files.ensure_task_file(TASK)
    assert error.value.code == "hash-mismatch" and not (tmp_path / "cache" / TASK.filename).exists()


def test_the_plan_of_a_pipeline_holds_its_task_file_until_it_is_present(tmp_path, monkeypatch):
    use_downloads_folder(tmp_path / "downloads")
    monkeypatch.setitem(mediapipe_files.task_files(), "mediapipe-hand", TASK)
    config = load_pipeline("mediapipe-hands-tasks@skellytracker")
    plan = plan_pipeline_download(config)
    assert [(item.key, item.bytes, item.path) for item in plan.items] == [
        ("mediapipe-hand", len(DATA), tmp_path / "downloads" / "models" / "mediapipe" / TASK.filename)]
    assert plan.licenses == (("mediapipe-hand", "Apache-2.0"),) and plan.hosts == ("storage.googleapis.com",)
    monkeypatch.setattr(download, "fetch", fake_fetch(DATA))
    download_models(plan)
    assert plan_pipeline_download(config).items == ()


def test_each_row_has_a_name_an_address_a_size_and_a_hash():
    for task in mediapipe_files.task_files().values():
        assert task.url.startswith("https://storage.googleapis.com/mediapipe-models/") and task.url.endswith(".task")
        assert task.bytes > 1_000_000 and len(task.sha256) == 64 and task.name and task.license == "Apache-2.0"
