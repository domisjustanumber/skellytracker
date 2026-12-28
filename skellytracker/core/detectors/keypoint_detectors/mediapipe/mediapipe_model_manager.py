"""The MediaPipe model of a detector, downloaded at its first use. `core/detectors/models/mediapipe_files.py` has the facts of each file."""
from __future__ import annotations

from enum import Enum
from pathlib import Path

from skellytracker.core.detectors.models.mediapipe_files import ensure_task_file, task_files


class MediapipePoseModelComplexity(str, Enum):
    LITE = "lite"
    FULL = "full"
    HEAVY = "heavy"


def _path(key: str) -> Path:
    return ensure_task_file(task_files()[key])


def get_pose_model_path(complexity: MediapipePoseModelComplexity) -> Path:
    return _path(f"mediapipe-pose-{complexity.value}")


def get_hand_model_path() -> Path:
    return _path("mediapipe-hand")


def get_face_model_path() -> Path:
    return _path("mediapipe-face")


def get_holistic_model_path() -> Path:
    return _path("mediapipe-holistic")
