"""The removal of downloads: only files that skellytracker downloaded go (decision 7QKD item 6)."""
import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from skellytracker.core.detectors import add_model_repository, download_models
from skellytracker.core.detectors.models import artifact_download as download
from skellytracker.core.eps import installer
from skellytracker.core.library import (
    LibraryError,
    LibraryProvider,
    delete_all_downloads,
    inventory,
    plan_file_download,
    read_library,
    remove_files,
    remove_pipeline,
    remove_provider,
)
from skellytracker.tests.detectors.test_generic_download import fake_fetch
from skellytracker.tests.library.conftest import (
    HIGH_RES,
    HOLISTIC,
    STANDARD,
    files,
    pipeline,
    put,
)


def test_a_remove_of_a_pipeline_keeps_a_file_that_another_complete_pipeline_uses(downloads):
    library = read_library()
    put({*pipeline(library, STANDARD).files, *pipeline(library, HIGH_RES).files})
    standard = pipeline(read_library(), STANDARD)
    assert all("rtmw" in file for file in standard.removes) and {keys for _, keys in standard.shares} == {(HIGH_RES,)}
    result = remove_pipeline(STANDARD)
    assert len(result.removed) == 2 and result.freed_bytes == 10 and not result.failed
    library = read_library()
    assert not pipeline(library, STANDARD).ready and pipeline(library, HIGH_RES).ready
    remove_pipeline(HIGH_RES)  # now nothing uses the person detector
    assert not any(file.place for file in files(read_library()).values())
    assert [path.name for path in (downloads / "models").iterdir() if path.is_dir()] == []  # no empty folder stays


def test_a_remove_of_one_precision_leaves_the_other(downloads):
    both = pipeline(read_library(), STANDARD).files
    put(both)
    remove_files([file for file in both if "fp32" in file])
    assert [file.precision for file in files(read_library()).values() if file.place] == ["fp16", "fp16"]
    assert pipeline(read_library(), STANDARD).ready


def test_a_file_of_the_user_and_an_absent_file_are_refused_and_nothing_goes(downloads):
    fp16, fp32, *_ = pipeline(read_library(), STANDARD).files
    put([fp16])
    put([fp32], downloaded=False)
    with pytest.raises(LibraryError, match="your own file"):
        remove_files([fp16, fp32])
    assert files(read_library())[fp16].place == "downloaded"
    with pytest.raises(LibraryError, match="not on this computer"):
        remove_files([pipeline(read_library(), HOLISTIC).files[0]])
    with pytest.raises(LibraryError, match="not on this computer"):
        remove_pipeline("nothing@lab")


def test_delete_all_downloads_leaves_each_file_of_the_user(downloads, monkeypatch):
    library = read_library()
    own, *others = pipeline(library, STANDARD).files
    put([own], downloaded=False)
    put([*others, *pipeline(library, HOLISTIC).files])
    add_model_repository("owner/name")
    (downloads / "pipelines").mkdir()
    (downloads / "pipelines" / "mine.pipeline.yaml").write_text("pipeline_id: mine", encoding="utf-8")
    partial = downloads / "models" / "yolox" / "a.onnx.part"
    partial.parent.mkdir()
    partial.write_bytes(b"half")
    provider = LibraryProvider("cuda", "NVIDIA CUDA", "", False, True, "downloaded", 700, 1000, "0.2.0", (), None)
    built_in = LibraryProvider("cpu", "CPU", "", False, None, None, 0, 0, None, (), None)
    monkeypatch.setattr(inventory, "_providers", lambda: [provider, built_in])
    asked = []
    monkeypatch.setattr(installer, "remove", lambda *, execution_provider: asked.append(execution_provider) or SimpleNamespace(failed=()))
    with pytest.raises(LibraryError, match="CPU is not a download"):
        remove_provider("cpu")
    result = delete_all_downloads()
    assert asked == ["cuda"] and len(result.removed) == 5 and result.freed_bytes == 4 * 5 + 1000 and not result.failed
    assert [file.id for file in files(read_library()).values() if file.place] == [own]
    assert (downloads / "sources.yaml").is_file() and (downloads / "pipelines" / "mine.pipeline.yaml").is_file() and not partial.exists()


def test_a_file_that_an_open_application_uses_stays_and_the_others_go(downloads, monkeypatch):
    fp = pipeline(read_library(), STANDARD).files
    put(fp)
    blocked, kind = files(read_library())[fp[0]].path, type(downloads)
    unlink = kind.unlink

    def refuse(self, *args, **options):
        if self == blocked:
            raise PermissionError(13, "in use")
        return unlink(self, *args, **options)

    monkeypatch.setattr(kind, "unlink", refuse)
    result = remove_files(fp)
    assert result.failed == ((blocked.name, "in-use"),) and len(result.removed) == 3
    assert files(read_library())[fp[0]].place == "downloaded"  # the next remove can take it


def test_a_download_of_one_file_writes_the_record_that_a_remove_needs(downloads, monkeypatch):
    holistic = pipeline(read_library(), HOLISTIC).files
    plan = plan_file_download(holistic)
    assert [item.key for item in plan.items] == ["mediapipe-holistic"] and plan.total_bytes == 13_683_609
    data = b"a task file"
    monkeypatch.setattr(download, "fetch", fake_fetch(data))
    item = replace(plan.items[0], sha256=hashlib.sha256(data).hexdigest(), url_sha256=hashlib.sha256(data).hexdigest())
    download_models(replace(plan, items=(item,)))
    record = json.loads((downloads / "models" / ".downloads.json").read_text(encoding="utf-8"))
    assert list(record["files"].values()) == [len(data)]
    assert files(read_library())[holistic[0]].place == "downloaded"
    assert remove_files(holistic).freed_bytes == len(data)
    onnx = plan_file_download([file for file in pipeline(read_library(), STANDARD).files if "fp16" in file and "yolox" in file])
    assert [(item.size, item.precision, item.bytes) for item in onnx.items] == [("m", "fp16", 50_784_136)]
    with pytest.raises(LibraryError, match="not in the list"):
        plan_file_download(["nothing"])


def test_a_download_whose_description_is_gone_can_still_be_removed(downloads):
    from skellytracker.core.detectors.models.download_record import record_download

    orphan = downloads / "models" / "gone@lab" / "1.0" / "gone.onnx"
    orphan.parent.mkdir(parents=True)
    orphan.write_bytes(b"1234")
    record_download(orphan)
    (model,) = [model for model in read_library().models if model.name == "gone.onnx"]
    assert (model.commercial_use, model.files[0].place, model.files[0].downloadable) == ("unknown", "downloaded", False)
    remove_files([model.files[0].id])
    assert not orphan.parent.parent.exists()
