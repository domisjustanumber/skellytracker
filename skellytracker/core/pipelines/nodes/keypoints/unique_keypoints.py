"""The node ``unique_keypoints``: the rows of its input, without each row that is a duplicate of an earlier row that stays.

Implements: node.unique_keypoints
"""
from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray

from skellytracker.core.detectors.processing.post.object_selection_nms import box_iou
from skellytracker.core.pipelines._runtime.context import FrameContext
from skellytracker.core.pipelines.nodes.flow.gate import keep_rows
from skellytracker.core.pipelines.nodes.params import UniqueKeypointsParams
from skellytracker.core.pipelines.values import InstanceKeypoints, PortInfo

READS_EMPTY: frozenset[str] = frozenset()


def output_info(
    node_id: str, params: UniqueKeypointsParams, inputs: dict[str, PortInfo]
) -> tuple[dict[str, PortInfo], list[dict[str, Any]]]:
    """Check V-node.unique_keypoints-1 and -2, and return the facts of the output: those of the input.

    Implements: node.unique_keypoints

    The params model checks that the names of -1 differ.
    """
    info = inputs["keypoints"]
    if unknown := sorted(set(params.base_points) - set(info.point_names)):
        raise ValueError(f"V-node.unique_keypoints-1: {node_id}: keypoints has no point {', '.join(unknown)}")
    if params.min_points > len(info.point_names):
        raise ValueError(f"V-node.unique_keypoints-2: {node_id}: min_points is {params.min_points}, and keypoints has {len(info.point_names)} points")
    return {"keypoints": info}, []


def prepare(node_id: str, params: UniqueKeypointsParams, inputs_info: dict[str, PortInfo], outputs_info: dict[str, PortInfo]) -> NDArray[np.intp]:
    """Return the columns of the two points of each pair of base points: shape ``(2, pairs)``."""
    names = inputs_info["keypoints"].point_names
    columns = np.array([names.index(name) for name in params.base_points], dtype=np.intp)
    return columns[np.array(np.triu_indices(len(columns), 1))]


def run(
    params: UniqueKeypointsParams, inputs: dict[str, InstanceKeypoints], state: Any, frame: FrameContext, infos: NDArray[np.intp]
) -> tuple[dict[str, InstanceKeypoints], None]:
    """Make each row a padding row that is a duplicate of an earlier row that stays. The node keeps no state.

    Implements: node.unique_keypoints

    `infos` is the result of `prepare`. A missing point has NaN, and a comparison with NaN is false:
    thus a missing point is never near, and a row with fewer than two base points has no base length,
    is no duplicate and has none.
    """
    value = inputs["keypoints"]
    xy = value.xy
    # `fmax` passes over the NaN of a pair with a missing point, and gives NaN only when each pair has one.
    lengths = np.fmax.reduce(np.linalg.norm(xy[:, infos[0]] - xy[:, infos[1]], axis=2), axis=1)
    limits = params.distance_ratio * np.maximum(lengths[:, None], lengths)
    near = (np.linalg.norm(xy[:, None] - xy, axis=3) < limits[:, :, None]).sum(axis=2)
    there = np.isfinite(xy).all(axis=2, keepdims=True)
    corners = np.concatenate([np.where(there, xy, np.inf).min(axis=1), np.where(there, xy, -np.inf).max(axis=1)], axis=1)
    corners = np.where(np.isfinite(corners), corners, 0.0)  # a row with no point: it has no base length, so its box decides nothing
    duplicate = (near >= params.min_points) & (box_iou(corners.T[:, :, None], corners) > params.iou_threshold)
    stays = value.present.copy()
    for row in np.flatnonzero(value.present):  # a row that goes removes none, so each row needs the result of the rows before it
        stays[row] = not (duplicate[:row, row] & stays[:row]).any()
    return {"keypoints": keep_rows(value, stays)}, None
