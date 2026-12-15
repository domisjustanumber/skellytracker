from __future__ import annotations

import logging

import cv2
import numpy as np
from numpy.typing import NDArray

from skellytracker.core.data_primitives import Keypoints
from skellytracker.core.detectors.calibration_detectors.charuco.charuco_board_definition import (
    CharucoBoardDefinition,
)

logger = logging.getLogger(__name__)

MINIMUM_CHARUCO_CORNERS_FOR_POSE = 6


def compute_board_pose(
    keypoints: Keypoints,
    board_def: CharucoBoardDefinition,
    camera_matrix: NDArray[np.float64],
    distortion_coefficients: NDArray[np.float64],
) -> tuple[NDArray[np.float32], NDArray[np.float32]] | None:
    """Estimate board pose from detected charuco corners via solvePnP.

    Returns (rotation_vector, translation_vector) or None if pose cannot be estimated. A corner with
    visibility 0 is not detected. The rules are those of `compute_board_pose_from_points`.
    """
    corner_ids, image_points = _collect_detected_charuco_points(keypoints, board_def)
    pose = compute_board_pose_from_points(corner_ids, image_points, board_def, camera_matrix, distortion_coefficients)
    return None if pose is None else (pose[0].astype(np.float32), pose[1].astype(np.float32))


def compute_board_pose_from_points(
    corner_ids: NDArray[np.integer],
    image_points: NDArray[np.floating],
    board_def: CharucoBoardDefinition,
    camera_matrix: NDArray[np.floating],
    distortion_coefficients: NDArray[np.floating],
) -> tuple[NDArray[np.float64], NDArray[np.float64]] | None:
    """Estimate the board pose from the ids and the image points of the detected charuco corners.

    `corner_ids` has N ids and `image_points` has N points, (N, 2) or (N, 1, 2), in the same order. A different
    count and an id that is not a corner of the board raise `ValueError`.
    Returns the rotation vector and the translation vector, each (3,) float64, or None:

    - A point that is not finite is dropped. The pose needs `MINIMUM_CHARUCO_CORNERS_FOR_POSE` points.
    - A camera matrix or a distortion that is not finite gives None: OpenCV 5 solvePnP gives success and
      a zero pose for such input.
    - A failed solvePnP and a result that is not finite (OpenCV 4.12) give None.

    The math runs in float64 (ADR-7Q3R).
    """
    ids = np.asarray(corner_ids).ravel()
    points = np.asarray(image_points, dtype=np.float64).reshape(-1, 2)
    if len(ids) != len(points):
        raise ValueError(f"corner_ids has {len(ids)} ids and image_points has {len(points)} points")
    if len(ids) and (ids.min() < 0 or ids.max() >= board_def.n_corners):
        raise ValueError(f"a corner id is not in 0 to {board_def.n_corners - 1}: {ids.tolist()}")
    if not (np.isfinite(camera_matrix).all() and np.isfinite(distortion_coefficients).all()):
        logger.warning("Cannot estimate board pose: the camera matrix or the distortion is not finite")
        return None
    finite = np.isfinite(points).all(axis=1)
    if finite.sum() < MINIMUM_CHARUCO_CORNERS_FOR_POSE:
        logger.debug(f"Cannot estimate board pose: need {MINIMUM_CHARUCO_CORNERS_FOR_POSE} corners, got {finite.sum()}")
        return None
    object_points = board_def.corner_positions_board_frame[ids[finite]].astype(np.float64)
    success, rvec, tvec = cv2.solvePnP(
        objectPoints=object_points,
        imagePoints=points[finite],
        cameraMatrix=np.asarray(camera_matrix, dtype=np.float64),
        distCoeffs=np.asarray(distortion_coefficients, dtype=np.float64),
    )
    if not success or not (np.isfinite(rvec).all() and np.isfinite(tvec).all()):
        logger.debug("solvePnP failed to estimate board pose")
        return None
    return np.squeeze(rvec).astype(np.float64), np.squeeze(tvec).astype(np.float64)


def transform_to_camera_coordinates(
    points_object: NDArray[np.floating],
    rvec: NDArray[np.floating],
    tvec: NDArray[np.floating],
) -> NDArray[np.float32]:
    """Transform object-frame points (N, 3) to camera-frame coordinates."""
    if points_object.ndim != 2 or points_object.shape[1] != 3:
        raise ValueError(f"Expected points shape (N, 3), got {points_object.shape}")
    rotation_matrix, _ = cv2.Rodrigues(rvec)
    return ((rotation_matrix @ points_object.T).T + tvec).astype(np.float32)


def _collect_detected_charuco_points(
    keypoints: Keypoints,
    board_def: CharucoBoardDefinition,
) -> tuple[NDArray[np.int64], NDArray[np.float64]]:
    """The id and the image point of each detected corner: a corner with visibility 0 is not detected."""
    ids, image_points = [], []
    for corner_id in range(board_def.n_corners):
        name = f"CharucoCorner-{corner_id}"
        if not keypoints.has_name(name):
            continue
        idx = keypoints.index_of(name)
        if keypoints.visibility[idx] == 0.0:
            continue
        ids.append(corner_id)
        image_points.append(keypoints.xyz[idx, :2])
    return np.array(ids, dtype=np.int64), np.array(image_points, dtype=np.float64).reshape(-1, 2)
