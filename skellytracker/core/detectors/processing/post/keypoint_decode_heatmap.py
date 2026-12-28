"""The 2D heatmap decode (section `post.keypoint.decode.heatmap`).

The keypoints are in the model-input pixels. The unprojection to the source image is the work of
`post/unprojection.py`.
"""
from __future__ import annotations

import numpy as np

from skellytracker.core.model_spec.model import KeypointDecodeSpec


def decode_heatmap(heatmap: np.ndarray, offsets: np.ndarray | None, decode: KeypointDecodeSpec) -> dict[str, np.ndarray]:
    """Decode one batch. Return `cells` (B, P, 2) as (col, row), `keypoints` (B, P, 2) and `scores` (B, P).

    Implements: post.keypoint.decode.heatmap

    `heatmap` (B, P, H, W) and `offsets` (B, 2 * P, H, W) are the raw values. `np.argmax` takes the
    first cell on a tie, and the first NaN of a map that holds one.
    """
    batch, points, height, width = heatmap.shape
    if (decode.refinement == "offsets") != (offsets is not None):
        raise ValueError(f"keypoint.decode.refinement is {decode.refinement}, but offsets are {'missing' if offsets is None else 'given'}")
    if offsets is not None and offsets.shape != (batch, 2 * points, height, width):
        raise ValueError(f"keypoint_offsets must have the shape (B, 2 * P, H, W) of the heatmap {heatmap.shape}, not {offsets.shape}")
    # The sigmoid does not change the order of the values, but it can make two high values equal in float32.
    values = heatmap.astype(np.float32, copy=False).reshape(batch, points, height * width)
    if decode.score_activation == "sigmoid":
        with np.errstate(over="ignore"):  # a very low value gives the score 0
            values = (1 / (1 + np.exp(-values))).astype(np.float32)
    flat = np.argmax(values, axis=-1)
    scores = np.clip(np.take_along_axis(values, flat[..., None], axis=-1)[..., 0], 0, 1)
    cells = np.stack([flat % width, flat // width], axis=-1)
    keypoints = (cells + decode.cell_offset) * decode.stride
    if offsets is not None:
        pairs = offsets.reshape(batch, points, 2, height * width)
        keypoints = keypoints + decode.offset_scale * np.take_along_axis(pairs, flat[..., None, None], axis=-1)[..., 0].astype(np.float64)
    return {"cells": cells, "keypoints": keypoints, "scores": scores}
