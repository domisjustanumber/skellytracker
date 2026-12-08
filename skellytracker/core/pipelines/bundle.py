"""The model files of the built-in pipelines, for the folder `models/` of an offline installer (decision S4T7 items 6 and 9).

    fill_models_folder("build/models")    # a build step; it uses the network

The folder gets the form of the bundled folder of model files (`SKELLYTRACKER_MODELS_DIR`):
`<key>/<version>/<filename>` for each ONNX file, and `mediapipe/` for the task files of MediaPipe.
The command `skellytracker-eps bundle` calls it. No other package code calls it.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from skellytracker.core.detectors import sources
from skellytracker.core.model_spec import artifacts


def _task_file(params: Any) -> Path:
    """The task file of a `mediapipe_tasks` node. The model manager of MediaPipe downloads a file that its cache does not hold."""
    from skellytracker.core.detectors.keypoint_detectors.mediapipe import mediapipe_model_manager as assets

    if params.variant == "body":
        return assets.get_pose_model_path(assets.MediapipePoseModelComplexity(params.size))
    url = {"holistic": assets.HOLISTIC_MODEL_URL, "hand": assets.HAND_MODEL_URL, "face": assets.FACE_MODEL_URL}[params.variant]
    return assets.get_model_path(url)


def _copy(file: Path, target: Path) -> Path:
    if not (target.is_file() and artifacts.file_sha256(target) == artifacts.file_sha256(file)):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, target)
    return target


def fill_models_folder(dest: Path | str, *, opener: Any = None) -> tuple[Path, ...]:
    """Write the model files of each built-in pipeline to `dest`. Return the files.

    An ONNX file that is not on this system downloads first, to the download folder, from the
    pinned commit of the repository `prod`. Raise `RuntimeError` when a file has no address or a
    wrong hash. A file of `dest` with the same bytes is not written again.
    """
    from skellytracker.core.detectors.catalog import get_detector
    from skellytracker.core.detectors.model_download import download_models, plan_model_download
    from skellytracker.core.pipelines.catalog import list_pipelines
    from skellytracker.core.pipelines.loading import load_pipeline

    dest, written = Path(dest), []
    for pipeline in list_pipelines():
        if pipeline.source != sources.BUILTIN_SOURCE or pipeline.superseded:
            continue
        for node in load_pipeline(pipeline.path).nodes:
            if node.type == "mediapipe_tasks":
                file = _task_file(node.params)
                written.append(_copy(file, dest / artifacts.MEDIAPIPE_FOLDER / file.name))
            if node.type != "onnx_model":
                continue
            params = node.params
            plan = plan_model_download([(params.key, params.size, params.precision)])
            if plan.no_address:
                raise RuntimeError(f"{pipeline.key}: no address for {list(plan.no_address)}")
            download_models(plan, opener=opener)
            entry = get_detector(params.key)
            for artifact in entry.artifacts:
                if artifact.size != params.size or params.precision not in (None, artifact.precision):
                    continue
                if not artifact.downloaded:
                    raise RuntimeError(f"{pipeline.key}: {artifact.filename} is not usable: {artifact.unavailable_reason}")
                written.append(_copy(artifact.path, dest / entry.key / entry.version / artifact.filename))
    return tuple(dict.fromkeys(written))


__all__ = ["fill_models_folder"]
