"""The import of files that another program made, such as a plugin of FreeMoCap (ADR-T6XK)."""
import hashlib
import threading
from pathlib import Path

import pytest
import yaml

from skellytracker.core.detectors import catalog
from skellytracker.core.library import (
    CancelledError,
    ImportRefusedError,
    LibraryError,
    import_files,
    read_library,
    replace_question,
)
from skellytracker.core.model_spec import IMPLEMENTED_SCHEMA_VERSIONS
from skellytracker.core.model_spec.artifacts import check_artifact_hash
from skellytracker.core.pipelines import load_offered_pipeline
from skellytracker.core.pipelines.editing import save_pipeline
from skellytracker.core.pipelines.loading import IMPLEMENTED_VERSIONS

FILES = {"models": ["lab/mouse/mouse.yaml"], "pipelines": ["pipelines/mouse.pipeline.yaml"], "landmark_schemas": ["landmark_schemas/lab_mouse.yaml"]}


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8", newline="\n")


def change(path: Path, **changes) -> None:
    write(path, yaml.safe_load(path.read_text(encoding="utf-8")) | changes)


@pytest.fixture
def work(tmp_path, downloads, monkeypatch) -> Path:
    """The work folder of a plugin with the name `lab`: a heatmap model with three points, its pipeline, and a file that is no part of them."""
    monkeypatch.setattr(catalog, "check_artifact_hash", check_artifact_hash)
    return make(tmp_path / "work")


def make(folder: Path, data: bytes = b"model") -> Path:
    points, source, float32 = ["nose", "left_ear", "tail"], {"name": "lab", "version": "1.0.0"}, {"fp32": "float32"}
    schema = {"name": "lab_mouse", "source": "A project of the user", "groups": [{"name": "points", "points": points}]}
    sidecar = {
        "schema_version": IMPLEMENTED_SCHEMA_VERSIONS[-1], "source": source, "model_id": "mouse", "display_name": "Mouse", "role": ["keypoint_detector"],
        "license": {"model": {"id": "unknown", "unknown_reason": "The user gave no license."}, "training_data": "unknown",
                    "training_data_unknown_reason": "The user did not name the training images."},
        "input": {"name": "image", "dtype": float32, "color_format": "rgb", "normalization": "imagenet",
                  "resize": {"method": "fit", "pad_value": 0, "interpolation": "linear"}},
        "batching": {"batch": 3, "batch_conversion": {"profile_id": "static-batch-v1"}},
        "outputs": [{"name": "heatmap", "dtype": float32, "shape": [-1, 3, -1, -1], "semantic": "heatmap"}],
        "keypoint": {
            "estimator_type": "bottom_up", "geometry": "2d", "landmark_schema": "lab_mouse", "point_names": points,
            "skeletons": [{"name": "project", "edges": []}],
            "decode": {"method": "heatmap", "score_activation": "sigmoid", "stride": 8, "cell_offset": 0.5, "refinement": "none"}},
        "sizes": {"640x480": {
            "input": {"shape": [-1, 3, 480, 640], "resize": {"target_size": [480, 640]}},
            "onnx": {"precision_artifacts": {"fp32": {"filename": "mouse.onnx", "sha256": hashlib.sha256(data).hexdigest()}}, "output_shapes": [[3, 3, 60, 80]]}}},
    }
    pipeline = {
        "schema_version": IMPLEMENTED_VERSIONS[-1], "pipeline_id": "mouse", "name": "Mouse", "description": "3 points.", "source": source,
        "nodes": [{"id": "subject", "type": "onnx_model", "inputs": {"image": "frame.image"}, "params": {"key": "mouse@lab==1.0.0", "size": "640x480"}}],
        "outputs": {"keypoints": "subject.keypoints"},
    }
    write(folder / "landmark_schemas/lab_mouse.yaml", schema)
    write(folder / "lab/mouse/mouse.yaml", sidecar)
    write(folder / "pipelines/mouse.pipeline.yaml", pipeline)
    (folder / "lab/mouse/mouse.onnx").write_bytes(data)
    (folder / "lab/mouse/checkpoint.pt").write_bytes(b"no part of the model")
    return folder


def state(downloads: Path) -> list[tuple[Path, bytes]]:
    return sorted((path, path.read_bytes()) for path in downloads.rglob("*") if path.is_file() and path.suffix in (".yaml", ".onnx"))


def test_an_import_gives_a_ready_pipeline_that_the_user_can_remove(downloads, work):
    imported = import_files(work, "lab", **FILES)
    assert (imported.pipelines, imported.models) == (("mouse@lab",), ("mouse@lab",))
    library = read_library()
    (pipeline,) = [item for item in library.pipelines if item.key == "mouse@lab"]
    (model,) = [item for item in library.models if item.id == "mouse@lab==1.0.0"]
    assert pipeline.ready and pipeline.made_by_user and pipeline.own_file and model.own_file and model.point_count == 3
    assert not list(downloads.rglob("checkpoint.pt")) and not list(downloads.glob(".import-*"))
    assert (work / "lab/mouse/mouse.onnx").is_file()


def test_a_replace_needs_the_word_of_the_user_and_names_the_other_pipelines(downloads, work, tmp_path):
    assert replace_question("lab", "mouse") is None
    import_files(work, "lab", **FILES)
    copy = load_offered_pipeline("mouse@lab").model_dump(mode="json", exclude_unset=True)
    save_pipeline(copy | {"pipeline_id": "my-copy", "source": {"name": "user", "version": "1.0.0"}})
    assert "can stop working when you replace it: my-copy@user" in replace_question("lab", "mouse")
    before, other = state(downloads), make(tmp_path / "other", b"other")
    with pytest.raises(ImportRefusedError, match="mouse is on this computer already"):
        import_files(other, "lab", **FILES)
    assert state(downloads) == before
    import_files(other, "lab", **FILES, replace=["mouse"])
    assert next(downloads.rglob("mouse.onnx")).read_bytes() == b"other"


@pytest.mark.parametrize(("file", "changes", "text"), [
    ("lab/mouse/mouse.yaml", {"source": {"name": "user", "version": "1.0.0"}}, "`source.name` must be lab"),
    ("lab/mouse/mouse.yaml", {"model_id": "rat"}, "not a sidecar"),
    ("lab/mouse/mouse.yaml", {"batching": None}, "mouse@lab: "),
    ("pipelines/mouse.pipeline.yaml", {"outputs": {"keypoints": "other.keypoints"}}, "mouse@lab: "),
    ("pipelines/mouse.pipeline.yaml", {"source": {"name": "skellytracker", "version": "1.0.0"}}, "`source.name` must be lab"),
])
def test_one_problem_refuses_the_whole_import_and_changes_nothing(downloads, work, tmp_path, file, changes, text):
    import_files(make(tmp_path / "first", b"first"), "lab", **FILES)
    before = state(downloads)
    change(work / file, **changes)
    with pytest.raises(ImportRefusedError, match=text):
        import_files(work, "lab", **FILES, replace=["mouse"])
    assert state(downloads) == before


def test_a_pipeline_can_use_a_model_that_is_not_downloaded_yet(downloads, work):
    person = {"id": "person", "type": "onnx_model", "inputs": {"image": "frame.image"}, "params": {"key": "yolox-person@openmmlab-exporter", "size": "m"}}
    file = work / "pipelines/mouse.pipeline.yaml"
    (mouse,) = yaml.safe_load(file.read_text(encoding="utf-8"))["nodes"]
    change(file, nodes=[person, mouse])
    import_files(work, "lab", **FILES)
    (pipeline,) = [item for item in read_library().pipelines if item.key == "mouse@lab"]
    assert (pipeline.ready, pipeline.problem) == (False, None)  # the window offers its download


def test_a_wrong_or_an_absent_onnx_file_is_refused(downloads, work):
    (work / "lab/mouse/mouse.onnx").write_bytes(b"changed")
    with pytest.raises(ImportRefusedError, match=r"mouse\.onnx"):
        import_files(work, "lab", **FILES)
    (work / "lab/mouse/mouse.onnx").unlink()
    with pytest.raises(ImportRefusedError, match="not beside the sidecar"):
        import_files(work, "lab", **FILES)
    assert state(downloads) == []


def test_a_pipeline_of_another_source_is_never_replaced(downloads, work):
    place = downloads / "pipelines/mouse.pipeline.yaml"
    write(place, {"pipeline_id": "mouse", "source": {"name": "user"}})
    assert replace_question("lab", "mouse") is None
    with pytest.raises(ImportRefusedError, match="Another pipeline on this computer has the id mouse"):
        import_files(work, "lab", **FILES, replace=["mouse"])
    assert [path for path, _ in state(downloads)] == [place]


def test_a_landmark_schema_of_a_model_that_stays_does_not_change(downloads, work):
    import_files(work, "lab", **FILES)
    sidecar = yaml.safe_load((work / FILES["models"][0]).read_text(encoding="utf-8"))
    write(work / "lab/rat/rat.yaml", sidecar | {"model_id": "rat"})
    (work / "lab/rat/mouse.onnx").write_bytes(b"model")
    change(work / FILES["landmark_schemas"][0], source="Another project")
    with pytest.raises(ImportRefusedError, match="lab_mouse belongs to mouse"):
        import_files(work, "lab", models=["lab/rat/rat.yaml"], landmark_schemas=FILES["landmark_schemas"])


@pytest.mark.parametrize("path", ["../outside.yaml", "lab/mouse/../../lab/mouse/mouse.yaml", "mouse.yaml"])
def test_a_file_at_another_place_is_refused(downloads, work, path):
    with pytest.raises(ImportRefusedError, match="the file must be at"):
        import_files(work, "lab", models=[path])


def test_the_name_of_a_source_of_skellytracker_and_a_cancel(downloads, work):
    with pytest.raises(ImportRefusedError, match="is the name of a source"):
        import_files(work, "skellytracker", **FILES)
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(CancelledError):
        import_files(work, "lab", **FILES, cancel=cancel)
    assert state(downloads) == []


@pytest.mark.parametrize("last", ["mouse", "lab_mouse.yaml", "mouse.pipeline.yaml"])
def test_a_replace_that_fails_moves_the_old_files_back(downloads, work, tmp_path, monkeypatch, last):
    import_files(work, "lab", **FILES)
    before, rename = state(downloads), Path.rename

    def locked(path, target):
        if Path(target).name == last and ".import-" in str(path) and path.parent.name != "old":
            raise PermissionError("another program holds the file")
        return rename(path, target)

    newer = make(tmp_path / "newer", b"other")
    change(newer / FILES["landmark_schemas"][0], source="The same points, trained again")
    with monkeypatch.context() as patch, pytest.raises(LibraryError):
        patch.setattr(Path, "rename", locked)
        import_files(newer, "lab", **FILES, replace=["mouse"])
    assert state(downloads) == before
    assert next(item for item in read_library().pipelines if item.key == "mouse@lab").ready


def test_an_import_deletes_the_folder_that_a_killed_import_left(downloads, work):
    for name in ("killed", "with-old-files/old"):
        (downloads / f".import-{name}").mkdir(parents=True)
    import_files(work, "lab", **FILES)
    assert [path.name for path in downloads.glob(".import-*")] == [".import-with-old-files"]
