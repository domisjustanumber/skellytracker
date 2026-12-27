"""The decode of `selection: nms` for one image (section `post.object.selection.nms`).

The score filter is in float32. The IoU and the score order are in float64. The box area has no
`+1`, as the ONNX `NonMaxSuppression` operator with `center_point_box` 0.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from skellytracker.core.detectors.processing.post.object_decode import (
    filter_classes,
    to_model_boxes,
    unproject_and_filter,
)
from skellytracker.core.detectors.processing.pre.preprocess import ResizeGeometry
from skellytracker.core.model_spec.model import NmsSpec, ObjectDecodeSpec


def box_iou(box: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """Return the IoU of one xyxy box with each of the `(N, 4)` xyxy boxes, in float64.

    `box` can hold a column `(M, 1)` for each corner value: the result is then the `(M, N)` IoU matrix.

    Implements: post.object.selection.nms

    The area of a box is `(x2 - x1) * (y2 - y1)`. The two corners of a box are any diagonal pair.
    When a box has zero area, or the intersection is empty, the IoU is 0.
    """
    ax1, ax2 = np.minimum(box[0], box[2]), np.maximum(box[0], box[2])
    ay1, ay2 = np.minimum(box[1], box[3]), np.maximum(box[1], box[3])
    bx1, bx2 = np.minimum(boxes[:, 0], boxes[:, 2]), np.maximum(boxes[:, 0], boxes[:, 2])
    by1, by2 = np.minimum(boxes[:, 1], boxes[:, 3]), np.maximum(boxes[:, 1], boxes[:, 3])
    area_a = (ax2 - ax1) * (ay2 - ay1)
    area_b = (bx2 - bx1) * (by2 - by1)
    inter_w = np.maximum(np.minimum(ax2, bx2) - np.maximum(ax1, bx1), 0.0)
    inter_h = np.maximum(np.minimum(ay2, by2) - np.maximum(ay1, by1), 0.0)
    inter = inter_w * inter_h
    union = area_a + area_b - inter
    valid = (area_a > 0.0) & (area_b > 0.0) & (inter > 0.0) & (union > 0.0)
    return np.where(valid, inter / np.where(union > 0.0, union, 1.0), 0.0)


def hard_nms(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float | int) -> np.ndarray:
    """Run greedy hard NMS over one group of candidates. Return the positions that stay, in visit order.

    Implements: post.object.selection.nms

    The function visits the candidates by descending score. A tie goes to the lower position. A
    candidate stays when its IoU with each box that stays before it is not more than
    `iou_threshold`.
    """
    order = np.lexsort((np.arange(scores.size), -scores))
    kept: list[int] = []
    while order.size:
        first, rest = order[0], order[1:]
        kept.append(int(first))
        order = rest[~(box_iou(boxes[first], boxes[rest]) > iou_threshold)]  # one array step for each kept box, not for each candidate
    return np.asarray(kept, np.int64)


def weighted_clusters(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float | int) -> tuple[np.ndarray, np.ndarray]:
    """Return the positions of each cluster of the weighted merge, one cluster after the other, and the start of each cluster.

    Implements: post.object.selection.nms

    The function visits the candidates by descending score. A tie goes to the lower position. The
    first candidate that remains is the first row of a cluster. The cluster also holds each other
    candidate that remains whose IoU with the box of the first row is more than `iou_threshold`.
    The clusters are in visit order, each with its first row first.
    """
    order = np.lexsort((np.arange(scores.size), -scores))
    members: list[np.ndarray] = []
    while order.size:
        inside = box_iou(boxes[order[0]], boxes[order]) > iou_threshold  # one array step for each cluster, not for each candidate
        inside[0] = True  # a first row with no area has the IoU 0 with itself: without this, the loop does not end
        members.append(order[inside])
        order = order[~inside]
    starts = np.cumsum([0, *(len(member) for member in members[:-1])], dtype=np.int64)[: len(members)]
    return np.concatenate([np.zeros(0, np.int64), *members]), starts


def weighted_mean(values: np.ndarray, scores: np.ndarray, starts: np.ndarray) -> np.ndarray:
    """Return `sum(s_i * v_i) / sum(s_i)` of each cluster, in float64.

    Implements: post.object.selection.nms

    `values` has one row for each cluster row, cluster after cluster, and `starts` gives the first
    row of each cluster (`weighted_clusters`). A sum reads only the rows of its cluster, so a value
    that is not finite changes only the mean of its cluster.
    """
    value = np.asarray(values, dtype=np.float64)
    shape = (-1, *([1] * (value.ndim - 1)))
    weight = np.asarray(scores, dtype=np.float64)
    return np.add.reduceat(value * weight.reshape(shape), starts, axis=0) / np.add.reduceat(weight, starts).reshape(shape)


def _candidates(boxes: Any, scores: Any, class_indices: Any, nms: NmsSpec) -> tuple[np.ndarray, np.ndarray, list[np.ndarray]]:
    """Return the boxes and the scores in float64, and the rows of each group that stay after step 1 and the class filter.

    The groups are the candidates of each class, or one group of all candidates when `class_agnostic` is true. A group has one row or more.
    """
    box = np.asarray(boxes, dtype=np.float64).reshape(-1, 4)
    score = np.asarray(scores, dtype=np.float64).reshape(-1)
    classes = np.asarray(class_indices, np.int64).reshape(-1)
    if not box.shape[0] == score.size == classes.size:
        raise ValueError(f"boxes, scores and class_indices need one row count: {box.shape[0]}, {score.size}, {classes.size}")
    rows = np.flatnonzero((score.astype(np.float32) > np.float32(nms.score_threshold)) & (classes >= 0))
    if nms.class_agnostic:
        return box, score, [rows] if rows.size else []
    return box, score, [rows[classes[rows] == c] for c in np.unique(classes[rows])]


def _output_order(rows: np.ndarray, score: np.ndarray, nms: NmsSpec) -> np.ndarray:
    """Return the positions of the survivor rows `rows` in output order: descending score, a tie to the lower row, then `post_nms_top_k`."""
    order = np.lexsort((rows, -score[rows]))
    return order if nms.post_nms_top_k is None else order[: nms.post_nms_top_k]


def select_nms(boxes: Any, scores: Any, class_indices: Any, nms: NmsSpec) -> np.ndarray:
    """Return the input rows that the NMS selection keeps, in output order (steps 1, 4 and 5).

    Implements: post.object.selection.nms

    `boxes` are `(Q, 4)` xyxy in model-input pixels. `class_indices` are the `(Q,)` class indexes
    after the class filter: -1 marks a candidate to drop. A candidate stays only when
    `score > nms.score_threshold`. The NMS runs for each class, or over all candidates when
    `class_agnostic` is true. The survivors of all classes are in descending score order. A tie
    goes to the lower row. `post_nms_top_k` keeps the first survivors.
    """
    box, score, groups = _candidates(boxes, scores, class_indices, nms)
    survivors = [group[hard_nms(box[group], score[group], nms.iou_threshold)] for group in groups]
    found = np.concatenate([np.zeros(0, np.int64), *survivors])
    return found[_output_order(found, score, nms)].astype(np.int64)


def select_weighted(boxes: Any, scores: Any, class_indices: Any, nms: NmsSpec) -> tuple[np.ndarray, np.ndarray]:
    """Return the input rows of each cluster of the weighted merge, and the start of each cluster (steps 1, 4 and 5).

    Implements: post.object.selection.nms

    The arguments are those of `select_nms`, and the merge runs for the same groups: each class, or
    all candidates when `class_agnostic` is true (skellyspecs ADR-4F2N). The clusters of all groups are in the output order
    of `select_nms`, by their first rows. `post_nms_top_k` keeps the first clusters: it limits the
    survivors, not the candidates of a cluster.
    """
    box, score, groups = _candidates(boxes, scores, class_indices, nms)
    clusters: list[np.ndarray] = []
    for group in groups:
        members, starts = weighted_clusters(box[group], score[group], nms.iou_threshold)
        clusters += np.split(group[members], starts[1:])
    first_rows = np.array([cluster[0] for cluster in clusters], np.int64)
    clusters = [clusters[position] for position in _output_order(first_rows, score, nms)]
    starts = np.cumsum([0, *(len(cluster) for cluster in clusters[:-1])], dtype=np.int64)[: len(clusters)]
    return np.concatenate([np.zeros(0, np.int64), *clusters]), starts


def decode_nms(
    boxes: Any,
    scores: Any,
    class_indexes: Any,
    decode: ObjectDecodeSpec,
    classes: Sequence[str | None],
    input_size: Sequence[int],
    geometry: ResizeGeometry | None,
    min_score: float | int | None = None,
    keypoints: Any = None,
) -> dict[str, np.ndarray]:
    """Run the decode of `selection: nms` for one image. Return `rows`, `scores`, `class_indices` and `boxes`.

    Implements: post.object.selection.nms

    `boxes` are the `(Q, 4)` boxes of the primary output, in `box_format` and `box_space`. `scores`
    are the `(Q,)` scores. `class_indexes` are the `(Q,)` model class indexes, or `None` when the
    sidecar has no class source: each candidate then has the class index 0. `classes` is
    `object.classes`. `input_size` is `(height, width)` of the model input. `min_score` is the
    value of the caller for the last filter. With `None`, it is `object.decode.min_score`.

    `rows` are the input rows in output order. The boxes are xyxy in source pixels. With no
    `geometry`, the unprojection, the clamp and the size filter do not run, and the boxes stay in
    model-input pixels.

    `keypoints` are the `(Q, P, 2)` keypoint rows of a model with both roles, in the coordinates of
    the given boxes. The result then also has `keypoints`: the keypoint rows of the output rows, in
    the same coordinates. With `nms.method: weighted`, a box and a keypoint row are the means of
    their cluster, a box has its corners in order, and `rows` holds the first row of each cluster:
    a survivor has the score and the class of that row.
    """
    if decode.nms is None:
        raise ValueError("the decode of selection: nms needs object.decode.nms")
    score = np.asarray(scores, dtype=np.float64).reshape(-1)
    model = to_model_boxes(np.asarray(boxes).reshape(-1, 4), decode, input_size)
    if class_indexes is None:
        class_indices = np.zeros(score.size, np.int64)
    else:
        class_indices = filter_classes(np.asarray(class_indexes).reshape(-1), classes, decode.keep_classes)
    points = None if keypoints is None else np.asarray(keypoints)
    if points is not None:
        # `-1` has no value with no row: the keypoint count then comes from the shape of the input.
        points = points.reshape(score.size, -1 if score.size else points.shape[1] if points.ndim == 3 else 0, 2)
    if decode.nms.method == "weighted":
        members, starts = select_weighted(model, score, class_indices, decode.nms)
        rows = members[starts]
        ordered = np.concatenate([np.minimum(model[:, :2], model[:, 2:]), np.maximum(model[:, :2], model[:, 2:])], axis=1)
        selected = weighted_mean(ordered[members], score[members], starts)
        if points is not None:
            points = weighted_mean(points[members], score[members], starts)
    else:
        rows = select_nms(model, score, class_indices, decode.nms)
        selected = model[rows]
        if points is not None:
            points = points[rows]
    positions, out_boxes = unproject_and_filter(selected, score[rows], decode, geometry, min_score)
    rows = rows[positions]
    found = {"rows": rows, "scores": score[rows], "class_indices": class_indices[rows], "boxes": out_boxes}
    if points is not None:
        found["keypoints"] = points[positions]
    return found
