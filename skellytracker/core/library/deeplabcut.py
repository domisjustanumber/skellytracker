"""The import of a DeepLabCut (DLC) project of the user: its trained model becomes a model and a pipeline of the user (ADR-5M3Z).

    install_converter()                          # one time: a download that the user starts (`deeplabcut_converter.py`)
    project = inspect_project(folder)            # the training runs and the video sizes
    import_project(folder, "My mouse", size=(640, 480))

The project folder is only read.
"""
from __future__ import annotations

import contextlib
import json
import re
import shutil
import tempfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from skellytracker.core.detectors.catalog import resolve_user_root
from skellytracker.core.eps._download import CancelledError, file_lock
from skellytracker.core.library.deeplabcut_converter import run_converter
from skellytracker.core.library.inventory import read_library
from skellytracker.core.library.results import LibraryError
from skellytracker.core.model_spec import IMPLEMENTED_SCHEMA_VERSIONS
from skellytracker.core.pipelines.catalog import user_pipelines_folder
from skellytracker.core.pipelines.editing import save_pipeline
from skellytracker.core.pipelines.loading import IMPLEMENTED_VERSIONS

SOURCE = "deeplabcut"
"""`source.name` of each imported model and pipeline."""
VERSION = "1.0.0"
"""A new import with the same name replaces the old one, so there is no second version."""

MAX_NAME = 50
STAGE, OLD = ".dlc-import", "old"

LICENSE_REASON = "The user imported this model and gave no license."
_UNKNOWN_LICENSE = {
    "model": {"id": "unknown", "unknown_reason": LICENSE_REASON},
    "training_data": "unknown",
    "training_data_unknown_reason": "The user imported this model and did not name the training images.",
}


class ProjectExistsError(LibraryError):
    """An import with this name is on the computer. The caller asks its user before it replaces that import."""


@dataclass(frozen=True)
class DeepLabCutProject:
    """What the converter found in the project. The caller asks its user for each fact that is not clear."""

    task: str
    runs: tuple[str, ...]
    run: str | None
    """The one run of the current iteration, or None: then the user selects one of `runs`."""
    video_sizes: tuple[tuple[int, int], ...]
    """(width, height). With none or more than one, the user gives the size of the camera picture."""


def inspect_project(folder: Path | str) -> DeepLabCutProject:
    """Read the project. Raise `LibraryError`, with a sentence for the user, when it has no model that the converter supports."""
    found = json.loads(run_converter("project.py", str(Path(folder).absolute())))
    return DeepLabCutProject(found["task"], tuple(found["runs"]), found["run"], tuple((width, height) for width, height in found["video_sizes"]))


def import_id(name: str) -> str:
    """The id of the model and of the pipeline for a name of the user. A pipeline id starts with a letter."""
    words = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if len(words) > MAX_NAME:  # the id is two times in the path of a model file, and Windows limits a path
        raise LibraryError(f"Give a name with {MAX_NAME} characters or fewer.")
    if re.fullmatch("con|prn|aux|nul|(com|lpt)[0-9]", words):
        raise LibraryError("Windows does not allow this name for a file. Give another name.")
    if not words:
        raise LibraryError("Give a name with a letter from a to z or a number.")
    return words if words[0].isalpha() else f"dlc-{words}"


def _places(model_id: str, user_root: Path | str | None) -> tuple[Path, Path]:
    """The pipeline file and the model folder of an import."""
    return user_pipelines_folder(user_root) / f"{model_id}.pipeline.yaml", resolve_user_root(user_root) / SOURCE / model_id


def check_new_name(name: str, user_root: Path | str | None = None) -> None:
    """Raise `ProjectExistsError` when an import with this name would replace something, and `LibraryError` for a name with no letter."""
    model_id = import_id(name)
    pipeline_file, model_folder = _places(model_id, user_root)
    if pipeline_file.exists() or (model_folder / f"{model_id}.yaml").exists():
        others = [pipeline for model in read_library(user_root).models if model.id.partition("==")[0] == f"{model_id}@{SOURCE}"
                  for pipeline in model.used_by if pipeline != f"{model_id}@{SOURCE}"]
        broken = f" These other pipelines use it and stop working when you replace it: {', '.join(others)}." if others else ""
        raise ProjectExistsError(f"{name} is on this computer already.{broken}")


def import_project(
    folder: Path | str, name: str, *, run: str | None = None, size: tuple[int, int] | None = None, replace: bool = False,
    user_root: Path | str | None = None, cancel: Any = None,
) -> str:
    """Convert the project, and save its model and a pipeline with the name `name`. Return the key of the pipeline.

    `run` and `size` (width, height) are necessary when `inspect_project` found no one value. Raise `ProjectExistsError`
    when the name is in use, unless `replace` is true. An error leaves each file as it was.
    """
    if not replace:
        check_new_name(name, user_root)
    model_id, root = import_id(name), resolve_user_root(user_root)
    pipeline_file, model_folder = _places(model_id, user_root)
    root.mkdir(parents=True, exist_ok=True)
    # Beside the user root: a rename to its place needs the same disk, and the catalog must not read it before.
    with file_lock(root.parent / f"{STAGE}.lock", cancel), _stage(root.parent) as temporary:
        stage = Path(temporary)
        converted = stage / SOURCE / model_id
        options = ["--model-id", model_id]
        options += ["--run", run] if run else []
        options += ["--size", f"{size[0]}x{size[1]}"] if size else []
        converted.parent.mkdir()
        run_converter("convert.py", str(Path(folder).absolute()), str(converted), *options, cancel=cancel)
        record = json.loads((converted / "export.json").read_text(encoding="utf-8"))
        for other in ("export.json", "raw_reference.npz"):  # not part of the model
            (converted / other).unlink()
        schema, sidecar, pipeline = _describe(record, name)
        schema_file = Path("landmark_schemas") / f"{schema['name']}.yaml"
        _write_yaml(stage / schema_file, schema)
        _write_yaml(converted / f"{model_id}.yaml", sidecar)
        saved = save_pipeline(pipeline, user_root=stage)  # with each check of the model and of the pipeline
        if cancel is not None and cancel.is_set():
            raise CancelledError(name)
        if not replace:
            check_new_name(name, user_root)  # again: the conversion took minutes
        try:
            _move_all([(converted, model_folder), (stage / schema_file, root / schema_file), (saved.path, pipeline_file)], stage / OLD)
        except OSError as error:
            raise LibraryError(f"The files of {name} could not be replaced. Stop tracking first, then import it again.") from error
        return saved.key


@contextlib.contextmanager
def _stage(parent: Path) -> Iterator[str]:
    """A temporary folder for one import. It first deletes what a killed import left, but never a folder that can hold the old files of the user."""
    for left in parent.glob(f"{STAGE}-*"):
        if not (left / OLD).exists():
            shutil.rmtree(left, ignore_errors=True)
    with tempfile.TemporaryDirectory(dir=parent, prefix=f"{STAGE}-", ignore_cleanup_errors=True) as temporary:
        yield temporary


def _move_all(moves: list[tuple[Path, Path]], old: Path) -> None:
    """Move each new file or folder to its place, and what was there to `old`. An error moves everything back."""
    old.mkdir()
    done: list[tuple[Path, Path]] = []
    try:
        for index, (new, place) in enumerate(moves):
            place.parent.mkdir(parents=True, exist_ok=True)
            for source, target in ((place, old / str(index)), (new, place)):
                if source.exists():
                    source.rename(target)
                    done.append((source, target))
    except OSError:
        for source, target in reversed(done):
            target.rename(source)
        raise


def _write_yaml(path: Path, data: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8", newline="\n")


def _describe(record: Mapping[str, Any], name: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """The landmark schema, the sidecar and the pipeline for `export.json` of the converter."""
    model_id, (width, height) = record["model_id"], record["input"]["size_wh"]
    # A point name of a pipeline has no `/` and no whitespace.
    points = {str(point): re.sub(r"[\s/]+", "_", str(point).strip()) for point in record["keypoints"]}
    edges = [[points[str(point)] for point in line] for line in record["skeleton"] if len(line) == 2]  # DLC does not check its skeleton
    if len(set(points.values())) != len(points):
        raise LibraryError("Two points of the project have the same name when spaces become underscores. Rename one in DeepLabCut.")
    schema = {"name": "DLC_" + model_id.replace("-", "_"), "source": f"The DeepLabCut project of the user: {name}",
              "groups": [{"name": "points", "points": list(points.values())}]}
    semantics = {"heatmap": "heatmap", "locref": "keypoint_offsets"}
    size, precisions = f"{width}x{height}", {file["precision"]: (file_name, file) for file_name, file in record["files"].items()}
    float32 = dict.fromkeys(precisions, "float32")  # also of the fp16 file
    sidecar = {
        "schema_version": IMPLEMENTED_SCHEMA_VERSIONS[-1],
        "source": {"name": SOURCE, "version": VERSION},
        "model_id": model_id, "display_name": name, "role": ["keypoint_detector"],
        "license": _UNKNOWN_LICENSE,
        "input": {"name": "image", "dtype": float32, "color_format": record["input"]["color_order"],
                  "normalization": record["input"]["normalization"], "resize": {"method": "fit", "pad_value": 0, "interpolation": "linear"}},
        "batching": {"batch": 3, "batch_conversion": {"profile_id": "static-batch-v1"}},
        "outputs": [{"name": output, "dtype": float32, "shape": [-1, shape[0], -1, -1], "semantic": semantics[output]}
                    for output, shape in record["outputs"].items()],
        "keypoint": {
            "estimator_type": "bottom_up", "geometry": "2d", "landmark_schema": schema["name"], "point_names": list(points.values()),
            "skeletons": [{"name": "project", "edges": edges}],
            "decode": record["decode"],
        },
        "sizes": {size: {
            "input": {"shape": [-1, 3, height, width], "resize": {"target_size": [height, width]}},
            "onnx": {"precision_artifacts": {precision: {"filename": file_name, "sha256": file["sha256"]} for precision, (file_name, file) in precisions.items()},
                     "output_shapes": [[3, *shape] for shape in record["outputs"].values()]}}},
    }
    pipeline = {
        "schema_version": IMPLEMENTED_VERSIONS[-1], "pipeline_id": model_id, "name": name,
        "description": f"{len(points)} points of a DeepLabCut project.",
        "source": {"name": SOURCE, "version": VERSION},
        "nodes": [{"id": "subject", "type": "onnx_model", "inputs": {"image": "frame.image"},
                   "params": {"key": f"{model_id}@{SOURCE}=={VERSION}", "size": size}}],
        "outputs": {"keypoints": "subject.keypoints"},
    }
    return schema, sidecar, pipeline


__all__ = ["DeepLabCutProject", "ProjectExistsError", "check_new_name", "import_project", "inspect_project"]
