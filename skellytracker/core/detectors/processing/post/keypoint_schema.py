"""The run-time rules of the keypoint schema: missing keypoints and derived points (section `post.keypoint.schema`)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from skellytracker.core.detectors.processing.pre.preprocess import ResizeGeometry


def mark_missing(keypoints: np.ndarray, scores: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Apply the rule of a missing keypoint, after the decode and the unprojection.

    Implements: post.keypoint.schema

    `keypoints` has the shape (..., P, D) and `scores` has the shape (..., P). A keypoint with a
    score `<= 0`, a NaN score, or a coordinate that is not finite is missing: each coordinate
    becomes NaN and the score becomes 0. The results are new float arrays. A host compares the
    scores with its thresholds after this rule.
    """
    points = np.array(keypoints, dtype=np.result_type(keypoints.dtype, np.float32))
    marked = np.array(scores, dtype=np.result_type(scores.dtype, np.float32))
    # A comparison with NaN is false, so a NaN score is missing too.
    missing = ~((marked > 0) & np.isfinite(points).all(axis=-1))
    points[missing] = np.nan
    marked[missing] = 0
    return points, marked


def crop_instances(
    keypoints: np.ndarray, crop_scores: Any = None, min_crop_score: float | None = None, class_values: Any = None,
    scores: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, NDArray[np.bool_], NDArray[np.int8]]:
    """Return the keypoints, their scores, the presence and the class of N instances of a top-down model.

    Implements: post.keypoint.schema

    `keypoints` has the shape (N, P, D), after the unprojection. `crop_scores` and `class_values`
    hold the N values of the outputs `crop_score` and `binary_class`, or None for a sidecar with no
    such output. An instance is present when its crop score is `> min_crop_score`, in float32: a
    NaN is not present. With no crop score, each instance is present. The class is 1 (`high`) for
    a value `> 0.5`, 0 (`low`) for each other number, and -1 for a NaN and for an instance that
    is not present. `scores` (N, P) holds the decode scores, or None for a decode with no keypoint
    score source: a keypoint of a present instance then has the score 1.0. A present instance keeps
    its decode scores. Each keypoint of an instance that is not present is missing, as a keypoint
    with a score `<= 0` or with a coordinate that is not finite.
    """
    count = len(keypoints)
    present = np.ones(count, dtype=bool)
    if crop_scores is not None:
        present = np.asarray(crop_scores, dtype=np.float32).reshape(count) > np.float32(min_crop_score)
    classes = np.full(count, -1, dtype=np.int8)
    if class_values is not None:
        values = np.asarray(class_values, dtype=np.float32).reshape(count)
        known = present & ~np.isnan(values)
        classes[known] = values[known] > np.float32(0.5)
    if scores is None:
        scores = np.ones(keypoints.shape[:2], dtype=np.float32)
    points, scores = mark_missing(keypoints, np.where(present[:, None], scores, scores.dtype.type(0)))
    return points, scores, present, classes


def depth_scale(depth_unit: str | None, space: str, geometry: ResizeGeometry) -> float:
    """Return the factor of `z` of a decoded keypoint, to source-image pixels along the x axis.

    Implements: post.keypoint.schema

    Only `pixel` has a factor: the scale of `x` of the two steps of the unprojection, with no shift.
    The factor of `affine_crop` is the crop width and not an entry of the matrix: such an entry is
    near 0 for an ROI with a rotation of 90 degrees.
    """
    if depth_unit != "pixel":
        return 1.0
    width = float(geometry.input_size[1])
    to_input = {"pixel": 1.0, "normalized_01": width, "normalized_11": width / 2}[space]
    method, values = geometry.method, geometry.values
    if method == "letterbox":
        return to_input * geometry.src_w / values["n_w"]
    if method == "stretch":
        return to_input * geometry.src_w / width
    if method == "fit":
        return to_input / values["scale"]
    if method == "affine_crop":
        return to_input * values["crop_w"] / width
    if method == "none":
        return to_input
    raise ValueError(f"unsupported resize method: {method!r}")


@dataclass(frozen=True)
class DerivedPoint:
    """One entry of `keypoint.derived_points`, with the columns of its sources."""

    sources: NDArray[np.intp]
    weights: NDArray[np.float64] | None
    """`(S, 1)` for a weighted sum. None for the mean of the sources, which is a copy when there is one source."""


def prepare_derived_points(point_names: Sequence[str], derived: Mapping[str, Any]) -> tuple[DerivedPoint, ...]:
    """Return the entries of `derived` (`KeypointSpec.derived_points`) for keypoints in the order of `point_names`.

    A name is the keypoint with that name, a list is the unweighted mean of its keypoints, and a map is
    the weighted sum with the weights as given.
    """
    index = {name: position for position, name in enumerate(point_names)}
    return tuple(
        DerivedPoint(
            np.array([index[name] for name in ([entry] if isinstance(entry, str) else entry)], dtype=np.intp),
            np.array(list(entry.values()), dtype=np.float64)[:, None] if isinstance(entry, Mapping) else None,
        )
        for entry in derived.values()
    )


def apply_derived_points(
    keypoints: np.ndarray, scores: np.ndarray, prepared: Sequence[DerivedPoint], present: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Compute prepared derived points. `derived_points` gives the rules and the shapes."""
    out_points = np.empty((*keypoints.shape[:-2], len(prepared), keypoints.shape[-1]), dtype=keypoints.dtype)
    out_scores = np.empty((*scores.shape[:-1], len(prepared)), dtype=scores.dtype)
    for position, entry in enumerate(prepared):
        sources = keypoints[..., entry.sources, :]
        point = sources.mean(axis=-2) if entry.weights is None else (sources * entry.weights).sum(axis=-2)
        missing = ~present[..., entry.sources].all(axis=-1)
        point[missing] = np.nan
        out_points[..., position, :] = point
        out_scores[..., position] = np.where(missing, 0, scores[..., entry.sources].min(axis=-1))
    return out_points, out_scores


def derived_points(
    keypoints: np.ndarray,
    scores: np.ndarray,
    point_names: Sequence[str],
    derived: Mapping[str, Any],
    present: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute the derived points of `keypoint.derived_points`, in the order of the map.

    Implements: post.keypoint.schema

    `keypoints` (..., P, D) and `scores` (..., P) are the results of `mark_missing`, in the order
    of `point_names`. `derived` is `KeypointSpec.derived_points` (`prepare_derived_points`). A derived
    point is missing when a source is missing: its coordinates are NaN and its score is 0. If not, its
    score is the minimum of the scores of its sources. Returns the
    coordinates (..., N, D) and the scores (..., N).

    `present` (..., P) tells which keypoints are not missing. With None, a keypoint is present when
    its score is `> 0`. Give it when `scores` are mapped scores: a mapped score of a present
    keypoint can be exactly 0 in float32 (`post.keypoint.score_map`).
    """
    if present is None:
        present = scores > 0
    return apply_derived_points(keypoints, scores, prepare_derived_points(point_names, derived), present)
