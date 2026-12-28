"""The node type `onnx_model`: one model of the sidecar spec, through the generic detectors.

Implements: node.onnx_model

The node does no model processing of its own. The generic detectors do the preprocessing, the
inference and the decode of the sidecar. The node makes the instance rows of the pipeline.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from skellytracker.core.pipelines._runtime.resolve import ResolvedNode
from skellytracker.core.pipelines.values import InstanceBoxes

Timer = Callable[[str, int, int], None]


class OnnxModelRunner:
    """One `onnx_model` node of a run. `sessions` holds one session for each device of the run."""

    def __init__(self, node: ResolvedNode, precision: str, sessions: Sequence[Any]) -> None:
        from skellytracker.core.detectors.generic.keypoint_detector import (
            GenericKeypointDetector,
        )
        from skellytracker.core.detectors.generic.object_detector import (
            GenericObjectDetector,
        )

        model = node.model
        self.node_id = node.id
        self.kind = model.kind
        self.outputs_info = node.outputs_info
        if self.kind == "object":
            self.detectors: list[Any] = [GenericObjectDetector(model.sidecar, model.size, precision, session, model.decode) for session in sessions]
        else:
            self.detectors = [GenericKeypointDetector(model.sidecar, model.size, precision, session) for session in sessions]
        # The side of the classes `low`, `high` and "no class", in the order of the class codes 0, 1 and -1 (`side_from_class`).
        self.sides: np.ndarray | None = None
        if (sides := node.node.params.side_from_class) is not None:
            names = model.sidecar.keypoint.binary_class
            self.sides = np.array([int(sides["right"] == names.low), int(sides["right"] == names.high), -1])

    def run(
        self, device: int, images: Sequence[Any], boxes: Sequence[InstanceBoxes] | None = None, timer: Timer | None = None,
    ) -> list[dict[str, Any]]:
        """Run the model on the images of one call, in one inference call. Return the outputs of each image.

        `device` is the index of the session. `images` holds host frames. An object detector gives
        `boxes`, and a model with both roles also gives `keypoints`. `boxes` holds the `boxes`
        value of each image of a top-down model: the model runs once for each present row with a valid
        crop. A row with no valid crop stays a padding row (skellyspecs ADR-2P5T), and so does a row
        whose instance is not present by its crop score (skellyspecs ADR-7HRC). A one-subject model
        (`kind` `one_subject`) takes no `boxes`, and gives one present row for each image
        (skellyspecs ADR-Z80X). `timer` gets the
        spans `preprocess`, `inference` and `postprocess`.
        """
        detector = self.detectors[device]
        if self.kind == "object":
            return [self._object_rows(found) for found in detector.detect(images, timer=timer)]
        if self.kind == "one_subject":
            pairs = {(index, 0): 1.0 for index in range(len(images))}
            found = detector.detect(images, timer=timer)
        else:
            rois = {(index, int(row)): value.boxes[row].tolist() for index, value in enumerate(boxes or ()) for row in np.flatnonzero(value.present)}
            pairs = {(index, row): boxes[index].instance_score[row] for (index, row), roi in rois.items() if detector.has_crop(roi)}
            found = detector.detect([images[index] for index, _ in pairs], [rois[pair] for pair in pairs], timer=timer)
        values = [self.outputs_info["keypoints"].empty() for _ in images]
        for position, ((index, row), instance_score) in enumerate(pairs.items()):
            if found.present is not None and not found.present[position]:
                continue
            value = values[index]
            value.xy[row] = found.keypoints[position]
            if found.z is not None:
                value.z[row] = found.z[position]
            if self.sides is not None:
                value.side[row] = self.sides[found.classes[position]]
            value.score[row] = found.scores[position]
            value.raw_score[row] = found.raw_scores[position]
            value.instance_score[row] = instance_score
            value.present[row] = True
        return [{"keypoints": value} for value in values]

    def _object_rows(self, found: Any) -> dict[str, Any]:
        """Return `boxes`, and `keypoints` of a model with both roles, of one image: the `I` detections with the highest scores, in descending score order.

        A tie goes to the lower row (pipeline.graph, Behaviour item 8). The decode of `selection: none` does not sort its rows.
        """
        rows = self.outputs_info["boxes"].max_instances
        best = np.argsort(-found.scores, kind="stable")[:rows]
        count = len(best)
        boxes = InstanceBoxes.empty(rows)
        xyxy = np.asarray(found.boxes[best], dtype=np.float64).reshape(count, 4)
        boxes.boxes[:count] = np.stack(
            [(xyxy[:, 0] + xyxy[:, 2]) / 2, (xyxy[:, 1] + xyxy[:, 3]) / 2, xyxy[:, 2] - xyxy[:, 0], xyxy[:, 3] - xyxy[:, 1], np.zeros(count)], axis=1,
        )
        boxes.instance_score[:count] = found.scores[best]
        boxes.class_index[:count] = found.class_indices[best]
        boxes.present[:count] = True
        if "keypoints" not in self.outputs_info:
            return {"boxes": boxes}
        value = self.outputs_info["keypoints"].empty()  # a one-stage model: row i of `keypoints` is the keypoint row of box row i
        value.xy[:count] = found.keypoints.keypoints[best]
        value.score[:count] = found.keypoints.scores[best]
        value.raw_score[:count] = found.keypoints.raw_scores[best]
        value.instance_score[:count] = found.scores[best]
        value.present[:count] = True
        return {"boxes": boxes, "keypoints": value}

    def close(self) -> None:
        """Release the sessions of the detectors."""
        for detector in self.detectors:
            detector.close()
