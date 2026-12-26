"""The node ``union_boxes``: the present rows of its inputs, without each later row that overlaps a row that stays.

Implements: node.union_boxes
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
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


def depends_on_previous_frame(inputs: Sequence[str], refs: Mapping[str, Sequence[str]]) -> bool:
    """Return true when an item of `inputs` depends on the previous frame (Behaviour step 4).

    Implements: node.union_boxes

    An item depends on it with the suffix `@prev`, or when it names a port of a node that has such an
    input. `refs` gives the port reference of each input of each node, `run_if` included.
    """
    return any(ref.endswith("@prev") or depends_on_previous_frame(refs.get(ref.split(".")[0], ()), refs) for ref in inputs)


def run(
    params: UnionBoxesParams, inputs: list[Any], state: Any, frame: FrameContext, infos: bool = False
) -> tuple[dict[str, InstanceBoxes], None]:
    """Give each candidate of the first input and each later candidate that overlaps no candidate that stays.

    Implements: node.union_boxes

    `infos` is the result of `depends_on_previous_frame` for the node. The node keeps no state.
    """
    out = InstanceBoxes.empty(params.max_instances)
    values = [value for value in inputs if not is_empty(value)]
    if not values:
        return {"boxes": out}, None
    present = np.concatenate([value.present for value in values])
    boxes = np.concatenate([value.boxes for value in values])[present]
    half = boxes[:, 2:4] / 2
    corners = np.concatenate([boxes[:, :2] - half, boxes[:, :2] + half], axis=1)
    stays = np.ones(len(boxes), dtype=bool)
    # A single image has no previous frame: a box that comes from one is then no box of this image, and it must remove none.
    if not (frame.running_mode == "image" and infos):
        overlaps = box_iou(corners.T[:, :, None], corners) > params.iou_threshold  # row i, column j: the candidates i and j
        first = 0 if is_empty(inputs[0]) else int(inputs[0].present.sum())
        for i in range(first, len(boxes)):  # a candidate that goes removes none, so each one needs the result of the ones before it
            stays[i] = not (overlaps[i, :i] & stays[:i]).any()
    rows = np.flatnonzero(stays)[: params.max_instances]
    for name in ROW_VALUES:
        getattr(out, name)[: len(rows)] = np.concatenate([getattr(value, name) for value in values])[present][rows]
    out.present[: len(rows)] = True
    return {"boxes": out}, None
