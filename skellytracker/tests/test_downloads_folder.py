"""The one downloads folder of an application (ADR-7QKD)."""
import os

import pytest

from skellytracker.core import downloads_folder as folder
from skellytracker.core.detectors import list_model_sources
from skellytracker.core.detectors.models.catalog import USER_ROOT_VARIABLE, resolve_user_root
from skellytracker.core.eps import store
from skellytracker.core.model_spec import artifacts
from skellytracker.core.pipelines.catalog import user_pipelines_folder


@pytest.fixture(autouse=True)
def no_folders(monkeypatch):
    for name in (folder.DOWNLOADS_VARIABLE, store.STORE_VARIABLE, artifacts.CACHE_VARIABLE, USER_ROOT_VARIABLE):
        monkeypatch.setenv(name, "")  # restored at the end, also when the test sets it


def test_each_download_goes_to_a_part_of_the_folder(tmp_path):
    folder.use_downloads_folder(tmp_path)
    assert store.store_root() == tmp_path / "execution_providers"
    assert artifacts.download_root() == resolve_user_root() == tmp_path / "models"
    assert user_pipelines_folder() == tmp_path / "pipelines"
    assert {source.root for source in list_model_sources()} == {tmp_path / "sources" / "prod", tmp_path / "sources" / "experimental"}
    assert tmp_path not in artifacts.default_hash_cache_path().parents  # a cache is no download


def test_with_no_folder_each_part_keeps_its_own_place(tmp_path):
    assert folder.downloads_folder() is None
    assert store.store_root().name == "eps" and store.store_root().parent == resolve_user_root().parent
    assert user_pipelines_folder() == resolve_user_root() / "pipelines"
    assert artifacts.download_root().parent == artifacts.default_hash_cache_path().parent


def test_the_variable_of_one_part_goes_before_the_folder(tmp_path):
    folder.use_downloads_folder(tmp_path / "downloads")
    os.environ[store.STORE_VARIABLE] = str(tmp_path / "eps")
    os.environ[artifacts.CACHE_VARIABLE] = str(tmp_path / "cache")
    os.environ[USER_ROOT_VARIABLE] = str(tmp_path / "root")
    assert store.store_root() == tmp_path / "eps"
    assert artifacts.download_root() == tmp_path / "cache" / "models"
    assert user_pipelines_folder() == tmp_path / "root" / "pipelines"
    assert user_pipelines_folder(tmp_path / "given") == tmp_path / "given" / "pipelines"
