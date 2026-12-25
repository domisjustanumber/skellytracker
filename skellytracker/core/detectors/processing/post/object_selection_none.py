"""The decode of `selection: none` for one image (section `post.object.selection.none`).

The rows of the model are final detections already. The host only filters them: it runs no NMS,
and it does not sort, pad or cut the rows.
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
from skellytracker.core.model_spec.model import ObjectDecodeSpec


def decode_none(
    boxes: Any,
    scores: Any,
    class_indexes: Any,
    decode: ObjectDecodeSpec,
    classes: Sequence[str | None],
    input_size: Sequence[int],
    geometry: ResizeGeometry | None,
    min_score: float | int | None = None,
) -> dict[str, np.ndarray]:
    """Run the decode of `selection: none` for one image. Return `rows`, `scores`, `class_indices` and `boxes`.

    Implements: post.object.selection.none

    `boxes` are the `(Q, 4)` boxes of the primary output, in `box_format` and `box_space`. `scores`
    are the `(Q,)` scores. `class_indexes` are the `(Q,)` model class indexes, or `None` when the
    sidecar has no class source: each row then has the class index 0. `classes` is
    `object.classes`. `input_size` is `(height, width)` of the model input. `min_score` is the
    value of the caller for the last filter. With `None`, it is `object.decode.min_score`.

    `rows` are the input rows that stay, in the order of the input: a keypoint row of a model with
    both roles has the row of its detection. `object.decode.max_detections` is the row count of the
    graph and not a limit of the host. The boxes are xyxy in source pixels. With no `geometry`, the
    unprojection, the clamp and the size filter do not run, and the boxes stay in model-input pixels.
    """
    score = np.asarray(scores, dtype=np.float64).reshape(-1)
    box = np.asarray(boxes).reshape(-1, 4)
    if box.shape[0] != score.size:
        raise ValueError(f"boxes and scores need one row count: {box.shape[0]} and {score.size}")
    if class_indexes is None:
        class_indices = np.zeros(score.size, np.int64)
    else:
        class_indices = filter_classes(np.asarray(class_indexes).reshape(-1), classes, decode.keep_classes)
    rows = np.flatnonzero(class_indices >= 0)
    positions, out_boxes = unproject_and_filter(to_model_boxes(box[rows], decode, input_size), score[rows], decode, geometry, min_score)
    rows = rows[positions]
    return {"rows": rows, "scores": score[rows], "class_indices": class_indices[rows], "boxes": out_boxes}
