"""The import of a DeepLabCut project, with small ONNX files in the place of the conversion (ADR-5M3Z)."""
import hashlib
import io
import json
import shutil
import sys
import tarfile
import threading
import time
import zipfile
from pathlib import Path

import pytest

from skellytracker.core.eps._download import CancelledError
from skellytracker.core.library import (
    LibraryError,
    ProjectExistsError,
    converter_status,
    deeplabcut,
    deeplabcut_converter,
    delete_all_downloads,
    environment,
    import_project,
    inspect_project,
    install_converter,
    read_library,
    remove_converter,
)
from skellytracker.core.pipelines import load_offered_pipeline
from skellytracker.core.pipelines.editing import save_pipeline
from skellytracker.core.tracker.tracker_presets import pipeline_point_metadata

KEYPOINTS = ("nose", "left ear", "tail/base")


def record(folder: Path, model_id: str, keypoints=KEYPOINTS, data: bytes = b"model") -> None:
    """Write what `convert.py` writes."""
    folder.mkdir(parents=True)
    files = {}
    for precision in ("fp32", "fp16"):
        content = data + precision.encode()
        name = f"{model_id}-640x480_b3_{precision}.onnx"
        (folder / name).write_bytes(content)
        files[name] = {"precision": precision, "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
    count = len(keypoints)
    (folder / "raw_reference.npz").write_bytes(b"")
    (folder / "export.json").write_text(json.dumps({
        "model_id": model_id, "keypoints": keypoints, "skeleton": [keypoints[:2], keypoints],
        "input": {"size_wh": [640, 480], "color_order": "rgb", "normalization": "imagenet"},
        "decode": {"method": "heatmap", "score_activation": "sigmoid", "stride": 8, "cell_offset": 0.5, "refinement": "offsets", "offset_scale": 7.2801},
        "outputs": {"heatmap": [count, 60, 80], "locref": [2 * count, 60, 80]}, "files": files}), encoding="utf-8")


@pytest.fixture
def converter(downloads, monkeypatch):
    """An installed converter that records its calls."""
    calls = []

    def run(script, *arguments, cancel=None):
        calls.append((script, *arguments))
        if script == "project.py":
            return json.dumps({"task": "openfield", "runs": ["a", "b"], "run": None, "video_sizes": [[640, 480]]})
        record(Path(arguments[1]), arguments[arguments.index("--model-id") + 1], run.keypoints, run.data)
        return ""

    run.keypoints, run.data, run.calls = KEYPOINTS, b"model", calls
    monkeypatch.setattr(deeplabcut, "run_converter", run)
    return run


def test_a_project_becomes_a_model_and_a_ready_pipeline(downloads, converter, tmp_path):
    project = inspect_project(tmp_path)
    assert (project.task, project.runs, project.run, project.video_sizes) == ("openfield", ("a", "b"), None, ((640, 480),))
    key = import_project(tmp_path, "2 Mice in a box", run="b", size=(640, 480))
    assert key == "dlc-2-mice-in-a-box@deeplabcut"
    assert converter.calls[-1][3:] == ("--model-id", "dlc-2-mice-in-a-box", "--run", "b", "--size", "640x480")
    library = read_library()
    (pipeline,) = [item for item in library.pipelines if item.key == key]
    (model,) = [item for item in library.models if item.id.startswith("dlc-2-mice")]
    assert pipeline.ready and pipeline.made_by_user and pipeline.problem is None and pipeline.name == "2 Mice in a box"
    assert (model.point_count, model.license.model.id, {file.place for file in model.files}) == (3, "unknown", {"own"})
    metadata = pipeline_point_metadata(load_offered_pipeline(key).model_dump(mode="json"))
    assert metadata.keypoint_names == ("nose", "left_ear", "tail_base")
    assert not list(downloads.glob(".import-*"))


def test_an_import_with_the_same_name_asks_first_and_then_replaces_everything(downloads, converter, tmp_path):
    key = import_project(tmp_path, "Mouse")
    with pytest.raises(ProjectExistsError, match="is on this computer already"):
        import_project(tmp_path, "mouse!")
    assert len(converter.calls) == 1  # it asks before the long conversion
    converter.keypoints, converter.data = ("snout", "tail"), b"other"
    assert import_project(tmp_path, "Mouse", replace=True) == key
    (model,) = [item for item in read_library().models if item.id.startswith("mouse@")]
    assert model.point_count == 2 and model.problem is None
    assert model.files[0].path.read_bytes().startswith(b"other")


def files_of(downloads: Path) -> list[tuple[Path, bytes]]:
    return sorted((path, path.read_bytes()) for path in downloads.rglob("*.*") if path.suffix in (".yaml", ".onnx"))


@pytest.mark.parametrize("last", ["mouse", "DLC_mouse.yaml", "mouse.pipeline.yaml"])
def test_a_replace_that_fails_moves_the_old_files_back(downloads, converter, tmp_path, monkeypatch, last):
    key = import_project(tmp_path, "Mouse")
    before, rename = files_of(downloads), Path.rename

    def locked(path, target):
        if Path(target).name == last and ".import-" in str(path) and path.parent.name != "old":
            raise PermissionError("another program holds the file")
        return rename(path, target)

    converter.data = b"other"
    with monkeypatch.context() as patch, pytest.raises(LibraryError, match="Stop tracking first"):
        patch.setattr(Path, "rename", locked)
        import_project(tmp_path, "Mouse", replace=True)
    assert files_of(downloads) == before
    assert next(item for item in read_library().pipelines if item.key == key).ready


def test_the_question_before_a_replace_names_the_copies_of_the_pipeline(downloads, converter, tmp_path):
    key = import_project(tmp_path, "Mouse")
    copy = load_offered_pipeline(key).model_dump(mode="json", exclude_unset=True)
    copy |= {"pipeline_id": "my-copy", "source": {"name": "user", "version": "1.0.0"}}
    save_pipeline(copy)
    with pytest.raises(ProjectExistsError, match="stop working when you replace it: my-copy@user"):
        import_project(tmp_path, "Mouse")


def test_a_pipeline_that_appears_during_the_conversion_is_not_replaced(downloads, converter, tmp_path, monkeypatch):
    place = downloads / "pipelines" / "mouse.pipeline.yaml"

    def convert(*arguments, cancel=None):
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text("of the user", encoding="utf-8")
        return converter(*arguments, cancel=cancel)

    monkeypatch.setattr(deeplabcut, "run_converter", convert)
    with pytest.raises(ProjectExistsError):
        import_project(tmp_path, "Mouse")
    assert place.read_text(encoding="utf-8") == "of the user" and not list(downloads.rglob("*.onnx"))


@pytest.mark.parametrize("name", ["!!!", "aux", "COM1", "m" * 51])
def test_a_name_that_cannot_be_a_file_is_refused_before_the_conversion(downloads, converter, tmp_path, name):
    with pytest.raises(LibraryError, match="name"):
        import_project(tmp_path, name)
    assert not converter.calls


def test_an_import_deletes_the_folder_that_a_killed_import_left(downloads, converter, tmp_path):
    for name in ("killed", "with-old-files"):
        (downloads / f".import-{name}").mkdir(parents=True)
    (downloads / ".import-with-old-files" / "old").mkdir()
    import_project(tmp_path, "Mouse")
    assert [path.name for path in downloads.glob(".import-*")] == [".import-with-old-files"]


def test_a_problem_changes_nothing(downloads, converter, tmp_path):
    import_project(tmp_path, "Mouse")
    before = files_of(downloads)
    converter.keypoints = ("left ear", "left_ear")
    with pytest.raises(LibraryError, match="same name"):
        import_project(tmp_path, "Mouse", replace=True)
    converter.keypoints, cancel = KEYPOINTS, threading.Event()
    cancel.set()
    with pytest.raises(CancelledError):
        import_project(tmp_path, "Mouse", replace=True, cancel=cancel)
    assert files_of(downloads) == before


# ---------- the converter ----------


@pytest.mark.parametrize("archive", ["uv-x86_64-pc-windows-msvc.zip", "uv-x86_64-unknown-linux-gnu.tar.gz"])
def test_an_install_is_complete_only_after_its_last_step(downloads, monkeypatch, archive):
    def fetch(url, sha256, target, cancel=None):
        if target.name == archive and archive.endswith(".zip"):
            with zipfile.ZipFile(target, "w") as opened:
                opened.writestr("uvx.exe", b"other")
                opened.writestr("uv.exe", b"uv")
        elif target.name == archive:
            with tarfile.open(target, "w:gz") as opened:
                info = tarfile.TarInfo(archive.removesuffix(".tar.gz") + "/uv")
                info.size = 2
                opened.addfile(info, io.BytesIO(b"uv"))
        else:
            target.write_bytes(b"")
        return target

    def sync(command, folder, cancel, given):
        assert Path(command[0]).read_bytes() == b"uv" and command[1:] == ["sync", "--frozen", "--no-dev"]
        python = deeplabcut_converter._python()
        python.parent.mkdir(parents=True, exist_ok=True)
        python.write_bytes(b"")
        if fails:
            raise RuntimeError("no network")

    for module in (deeplabcut_converter, environment):
        monkeypatch.setattr(module, "platform_tag", lambda: "this")
        monkeypatch.setattr(module, "fetch", fetch)
    monkeypatch.setitem(environment.UV_ARCHIVES, "this", (archive, "0" * 64))
    monkeypatch.setattr(environment, "run", sync)
    phases, fails = [], True
    with pytest.raises(LibraryError, match="Download the DeepLabCut converter first"):
        inspect_project(downloads)
    with pytest.raises(RuntimeError):
        install_converter()
    assert not converter_status().installed
    fails = False
    install_converter(progress=phases.append)
    folder = downloads / "deeplabcut_converter"
    assert converter_status().installed and phases == ["download", "install"]
    assert not (folder / environment.SETUP).exists()
    moved = downloads.with_name("moved")
    monkeypatch.setattr(deeplabcut_converter, "converter_folder", lambda: moved / "deeplabcut_converter")
    shutil.copytree(downloads, moved)
    assert not converter_status().installed  # its Python holds the old path
    monkeypatch.setattr(deeplabcut_converter, "converter_folder", lambda: folder)
    assert converter_status().installed
    monkeypatch.setattr(deeplabcut_converter, "CONVERTER_COMMIT", "a newer one")
    assert not converter_status().installed
    assert remove_converter().removed == ("deeplabcut_converter",) and not folder.exists()
    with pytest.raises(LibraryError, match="not on this computer"):
        remove_converter()


def test_delete_all_downloads_also_deletes_the_converter(downloads):
    (downloads / "deeplabcut_converter").mkdir(parents=True)
    assert "deeplabcut_converter" in delete_all_downloads().removed
    assert not (downloads / "deeplabcut_converter").exists()


def test_the_converter_gives_its_sentence_and_stops_at_a_cancel(downloads, monkeypatch):
    (downloads / "deeplabcut_converter").mkdir(parents=True)
    # `uv sync` would change the environment of the user, and Matplotlib would not start.
    for name in ("PYTHONPATH", "PYTHONSAFEPATH", "UV_PROJECT_ENVIRONMENT", "MPLBACKEND", "VIRTUAL_ENV"):
        monkeypatch.setenv(name, "of the user")

    def python(code, cancel=None):
        return environment.run([sys.executable, "-c", code], downloads, cancel)

    assert python("import os; print([name for name, value in os.environ.items() if value == 'of the user'], 'é')") == "[] é"
    with pytest.raises(LibraryError, match="^No model here.$"):
        python("import sys; print('a warning', file=sys.stderr); sys.exit('error: No model here.')")
    with pytest.raises(RuntimeError, match="ZeroDivisionError"):
        python("1/0")
    cancel, start = threading.Event(), time.monotonic()
    threading.Timer(0.5, cancel.set).start()
    with pytest.raises(CancelledError):
        python("import time; time.sleep(60)", cancel)
    assert time.monotonic() - start < 20
