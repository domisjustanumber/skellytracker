"""The node ``smooth_keypoint_scores``: a blend of the score of each point with its scores on the frames before.

Implements: node.smooth_keypoint_scores
"""
from __future__ import annotations

import dataclasses
from typing import Any

import numpy as np
from numpy.typing import NDArray

from skellytracker.core.pipelines._runtime.context import FrameContext
from skellytracker.core.pipelines.nodes.params import SmoothKeypointScoresParams
from skellytracker.core.pipelines.values import InstanceKeypoints, PortInfo

# An empty input stops the node, so the state stays (Behaviour step 2).
READS_EMPTY: frozenset[str] = frozenset()


def output_info(
    node_id: str, params: SmoothKeypointScoresParams, inputs: dict[str, PortInfo]
) -> tuple[dict[str, PortInfo], list[dict[str, Any]]]:
    """Return the facts of the output ``keypoints``: those of the input. The node has no load rule of its own.

    Implements: node.smooth_keypoint_scores
    """
    return {"keypoints": inputs["keypoints"]}, []


def run(
    params: SmoothKeypointScoresParams, inputs: dict[str, InstanceKeypoints], state: NDArray[np.float64] | None, frame: FrameContext,
    infos: Any = None,
) -> tuple[dict[str, InstanceKeypoints], NDArray[np.float64] | None]:
    """Blend the score of each point that has a measurement. Return the output and the new state.

    Implements: node.smooth_keypoint_scores

    The state of one camera is ``s`` of each point: ``(I, P)`` in float64, and NaN for an empty ``s``. No score is NaN
    (pipeline.graph, Behaviour item 8). ``run`` makes a new state at each call and changes no array in place.
    """
    keypoints = inputs["keypoints"]
    if frame.running_mode == "image":
        return {"keypoints": keypoints}, None
    score = keypoints.score
    if state is None:
        state = np.full(score.shape, np.nan)
    weight = 1.0 / (1.0 + params.period_frames)
    measured = keypoints.present[:, None] & ~np.isnan(keypoints.xy).any(axis=2)
    blended = np.where(np.isnan(state), score, weight * score + (1.0 - weight) * state)
    return {"keypoints": dataclasses.replace(keypoints, score=np.where(measured, blended, score))}, np.where(measured, blended, state)
