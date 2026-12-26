"""The node ``union_boxes``: the present rows of its inputs, without each row that a later row overlaps.

Implements: node.union_boxes
"""
from __future__ import annotations

from typing import Any

import numpy as np

from skellytracker.core.detectors.processing.post.object_selection_nms import box_iou
from skellytracker.core.pipelines._runtime.context import FrameContext
from skellytracker.core.pipelines.params import UnionBoxesParams
from skellytracker.core.pipelines.values import InstanceBoxes, PortInfo, is_empty

# The node reads an empty input as a value with no present row, so no empty input stops it (Behaviour step 1).
READS_EMPTY: frozenset[str] = frozenset({"*"})
ROW_VALUES = ("boxes", "instance_score", "class_index", "track_ids")


def output_info(node_id: str, params: UnionBoxesParams, inputs: list[PortInfo]) -> tuple[dict[str, PortInfo], list[dict[str, Any]]]:
    """Check V-node.union_boxes-1, and return the facts of the output ``boxes``. The node is its instance source.

    Implements: node.union_boxes

    The output is not tracked, also when each input is: two tracked inputs can hold the same track id.
    """
    names = {info.class_names for info in inputs if info.class_names is not None}
    if len(names) > 1:
        raise ValueError(f"V-node.union_boxes-1: {node_id}: the inputs have different class_names: {sorted(map(list, names), key=str)}")
    out = PortInfo(
        "boxes", max_instances=params.max_instances, instance_source=node_id, class_names=next(iter(names), None), tracked=False,
    )
    return {"boxes": out}, []


def run(
    params: UnionBoxesParams, inputs: list[Any], state: Any, frame: FrameContext, infos: Any = None
) -> tuple[dict[str, InstanceBoxes], None]:
    """Give the candidates that no later candidate overlaps, in candidate order. The node keeps no state.

    Implements: node.union_boxes
    """
    out = InstanceBoxes.empty(params.max_instances)
    values = [value for value in inputs if not is_empty(value)]
    if not values:
        return {"boxes": out}, None
    present = np.concatenate([value.present for value in values])
    boxes = np.concatenate([value.boxes for value in values])[present]
    half = boxes[:, 2:4] / 2
    corners = np.concatenate([boxes[:, :2] - half, boxes[:, :2] + half], axis=1)
    overlaps = box_iou(corners.T[:, :, None], corners) > params.iou_threshold  # row i, column j: the candidates i and j
    rows = np.flatnonzero(~np.triu(overlaps, 1).any(axis=1))[: params.max_instances]
    for name in ROW_VALUES:
        getattr(out, name)[: len(rows)] = np.concatenate([getattr(value, name) for value in values])[present][rows]
    out.present[: len(rows)] = True
    return {"boxes": out}, None
