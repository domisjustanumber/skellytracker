"""The model sources and the `source` and `channel` of a catalog entry (decision T0C1), with no network."""
from __future__ import annotations

from pathlib import Path

import pytest

from skellytracker.core.detectors import ModelSourceError, add_model_source, list_detectors, list_model_sources, remove_model_source, sources
from skellytracker.core.pipelines import list_pipelines
from skellytracker.tests.detectors.test_catalog import BASES, all_sections, onnx_entries, private_hash_cache, put  # noqa: F401, F811 - fixtures


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "user"


def test_the_project_sources_are_prod_and_experimental_and_the_user_adds_and_removes_sources(root: Path, tmp_path: Path) -> None:
    project = list_model_sources(root)
    assert [(source.name, source.channel, source.repository.split("/")[1]) for source in project] == [
        ("prod", "prod", "freemocap"),
        ("experimental", "experimental", "freemocap-experimental"),
    ]
    assert project[0].root == tmp_path / "sources" / "prod" and project[0].folder is None

    folder = tmp_path / "lab models"
    folder.mkdir()
    added = add_model_source("lab", folder=folder, user_root=root)
    assert (added.channel, added.root, added.repository) == ("user", folder, None)
    remote = add_model_source("lab-hf", repository="https://huggingface.co/owner/name/", user_root=root)
    assert (remote.channel, remote.root, remote.repository) == ("user", tmp_path / "sources" / "lab-hf", "owner/name")
    assert [source.name for source in list_model_sources(root)] == ["prod", "experimental", "lab", "lab-hf"]
    assert (tmp_path / sources.USER_SOURCES_FILE).is_file() and not (tmp_path / "sources").exists()

    remove_model_source("lab", root)
    assert [source.name for source in list_model_sources(root)] == ["prod", "experimental", "lab-hf"]
    assert folder.is_dir()  # a remove deletes no file


@pytest.mark.parametrize(
    ("name", "options", "message"),
    [
        ("prod", {"repository": "owner/name"}, "reserved"),
        ("user", {"repository": "owner/name"}, "reserved"),
        ("Lab", {"repository": "owner/name"}, "lower-case"),
        ("lab", {}, "exactly one"),
        ("lab", {"folder": "FOLDER", "repository": "owner/name"}, "exactly one"),
        ("lab", {"repository": "https://example.org/models"}, "<owner>/<name>"),
        ("lab", {"folder": "MISSING"}, "not an existing folder"),
    ],
)
def test_a_source_that_is_not_valid_is_refused_and_writes_nothing(root: Path, tmp_path: Path, name: str, options: dict, message: str) -> None:
    (tmp_path / "FOLDER").mkdir()
    options = {field: str(tmp_path / value) if field == "folder" else value for field, value in options.items()}
    with pytest.raises(ModelSourceError, match=message):
        add_model_source(name, user_root=root, **options)
    assert not (tmp_path / sources.USER_SOURCES_FILE).exists()
    with pytest.raises(ModelSourceError, match="no source"):
        remove_model_source("lab", root)


def test_a_sources_file_with_a_fault_is_an_error_that_names_the_file(root: Path, tmp_path: Path) -> None:
    (tmp_path / sources.USER_SOURCES_FILE).write_text("sources: {lab: {folder: relative/path}}\n", encoding="utf-8")
    with pytest.raises(ModelSourceError, match="absolute path"):
        list_model_sources(root)
    (tmp_path / sources.USER_SOURCES_FILE).write_text("sources: [lab]\n", encoding="utf-8")
    with pytest.raises(ModelSourceError, match="sources.yaml"):
        list_model_sources(root)


def test_each_entry_gives_the_source_and_the_channel_of_its_root(root: Path, tmp_path: Path, all_sections: None) -> None:  # noqa: F811
    folder = tmp_path / "lab"
    lab = BASES["nms"]()
    lab["source"]["name"] = "lab-exporter"
    put(folder, lab)
    put(tmp_path / "sources" / "experimental", BASES["nms"]())  # the files that a download of `experimental` wrote
    add_model_source("lab", folder=folder, user_root=root)
    found = {entry.key: (entry.source, entry.channel, entry.available) for entry in onnx_entries(root)}
    assert found["demo@lab-exporter"] == ("lab", "user", True)
    assert found["demo@demo-exporter"] == ("experimental", "experimental", True)
    static = {(entry.source, entry.channel) for entry in list_detectors(root) if entry.category != "onnx"}
    assert static == {("skellytracker", "builtin")}  # the fixture of these tests gives the catalog no package root

    pipelines = list_pipelines(root)
    assert pipelines and {(entry.source, entry.channel) for entry in pipelines} == {("skellytracker", "builtin")}
