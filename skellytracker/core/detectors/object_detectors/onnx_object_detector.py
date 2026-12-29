"""The generic object detector: one object model of the sidecar spec, on a batch of images."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any  # noqa: F401 - beartype reads the inherited hints here

import numpy as np

from skellytracker.core.detectors.keypoint_detectors.onnx_keypoint_detector import (
    KeypointDetections,
)
from skellytracker.core.detectors.models.inference import GenericDetector
from skellytracker.core.detectors.processing.post.keypoint_schema import (
    derived_points,
    mark_missing,
)
from skellytracker.core.detectors.processing.post.object_decode import clamp
from skellytracker.core.detectors.processing.post.object_selection_nms import decode_nms
from skellytracker.core.detectors.processing.post.object_selection_none import (
    decode_none,
)
from skellytracker.core.detectors.processing.post.object_selection_top_k import (
    decode_top_k,
)
from skellytracker.core.detectors.processing.post.unprojection import unproject_points
from skellytracker.core.detectors.processing.pre.preprocess import ResizeGeometry
from skellytracker.core.model_spec.model import ObjectDecodeSpec, SidecarSpec
from skellytracker.core.model_spec.sections import unimplemented_sections

_PRIMARY = ("packed_detections", "boxes")


@dataclass(frozen=True)
class ObjectDetections:
    """The final detections of one image.

    They are in descending score order, but for `selection: none`: its detections keep the order of
    the model rows. `boxes` are (N, 4) xyxy in source pixels, float64. `scores` are (N,) float64.
    `class_indices` are (N,) int64 indexes into `object.classes`. `keypoints` holds the keypoints of
    the N detections of a model with both roles, row for row. It is None for a model with no keypoints.
    """

    boxes: np.ndarray
    scores: np.ndarray
    class_indices: np.ndarray
    keypoints: KeypointDetections | None = None


def read_object_outputs(
    outputs: Mapping[str, np.ndarray], sidecar: SidecarSpec, decode: ObjectDecodeSpec
) -> tuple[np.ndarray, np.ndarray | None, np.ndarray | None]:
    """Return the boxes (B, Q, 4), the scores (B, Q) and the class indexes (B, Q) of the object outputs.

    Implements: post.object.outputs

    `outputs` maps each output name to its tensor. The primary output is the one that
    `boxes_output` names, else the one output with the semantic `packed_detections` or `boxes`. The
    boxes of a `packed_detections` output are `fields[0:4]`. The scores are the `score_field`
    column or the `scores_output` tensor, else None. The class indexes are the `class_field`
    column, else None: the sidecar then has no class source in the rows.
    """
    primary = next(
        spec for spec in sidecar.outputs
        if spec.semantic in _PRIMARY and decode.boxes_output in (None, spec.name)
    )
    rows = outputs[primary.name]
    fields = primary.fields or []
    scores = classes = None
    if decode.score_field is not None:
        scores = rows[..., fields.index(decode.score_field)]
    elif decode.scores_output is not None:
        scores = outputs[decode.scores_output]
    if decode.class_field is not None:
        classes = rows[..., fields.index(decode.class_field)]
    return rows[..., :4], scores, classes


def read_packed_keypoints(outputs: Mapping[str, np.ndarray], sidecar: SidecarSpec) -> tuple[np.ndarray, np.ndarray] | None:
    """Return the positions (B, Q, P, 2) and the scores (B, Q, P) of the packed keypoints, or None for a model with none.

    Implements: post.keypoint.bottom_up

    Component `c` of keypoint `k` is the column `offset + k * len(components) + index(c)` of the
    `packed_detections` output. The positions are in `object.decode.box_space`. With no `score`
    component, a keypoint has no score source: its score is 1 (`post.keypoint.schema`).
    """
    primary = next((spec for spec in sidecar.outputs if spec.packed_keypoints is not None), None)
    if primary is None:
        return None
    components = primary.packed_keypoints.components
    rows = outputs[primary.name]
    packed = rows[..., primary.packed_keypoints.offset :]
    # The count is explicit: `-1` has no value for an output with no row.
    points = packed.reshape(*rows.shape[:-1], packed.shape[-1] // len(components), len(components))
    xy = points[..., [components.index("x"), components.index("y")]]
    if "score" in components:
        return xy, points[..., components.index("score")]
    return xy, np.ones(xy.shape[:-1], np.float32)


def decode_row_keypoints(
    xy: np.ndarray, scores: np.ndarray, sidecar: SidecarSpec, decode: ObjectDecodeSpec, geometry: ResizeGeometry
) -> KeypointDetections:
    """Return the keypoints of the N kept detection rows of one image, in source pixels.

    Implements: post.keypoint.decode.coordinate

    `xy` (N, P, 2) are in `object.decode.box_space`, and `scores` are (N, P). The keypoints take
    the unprojection of the boxes. `keypoint.decode.clamp_keypoints` clamps them to the source
    image before the missing rule (`post.keypoint.schema`); `clamp_boxes` does not. A
    `coordinate` size has no score map, so the scores are the raw scores.
    """
    keypoint = sidecar.keypoint
    points = unproject_points(xy, decode.box_space, geometry)
    if keypoint.decode.clamp_keypoints:
        points = clamp(points, geometry.src_w, geometry.src_h)
    points, marked = mark_missing(points, scores)
    derived, derived_scores = derived_points(points, marked, keypoint.point_names, keypoint.derived_points)
    return KeypointDetections(points, marked, derived, derived_scores, marked)


def decode_objects(
    outputs: Mapping[str, np.ndarray],
    sidecar: SidecarSpec,
    decode: ObjectDecodeSpec,
    geometries: Sequence[ResizeGeometry],
    min_score: float | int | None = None,
) -> list[ObjectDetections]:
    """Decode the object outputs of a batch of images with the mode of `decode.selection`.

    Implements: post.object.decode

    `geometries` holds the resize geometry of each image. `min_score` is the value of the caller
    for the last filter. With None, it is `decode.min_score`. A model with packed keypoints also
    gives the keypoint row of each detection that stays (`post.keypoint.bottom_up`).
    """
    boxes, scores, classes = read_object_outputs(outputs, sidecar, decode)
    packed = read_packed_keypoints(outputs, sidecar)
    logits = None
    if decode.selection == "top_k":
        spec = next(spec for spec in sidecar.outputs if spec.name == decode.class_logits_output)
        logits = np.moveaxis(outputs[spec.name], spec.class_axis, -1)
    elif scores is None:
        raise ValueError(f"selection: {decode.selection} needs a score source: score_field or scores_output")
    results = []
    for index, geometry in enumerate(geometries):
        if logits is not None:
            found = decode_top_k(
                boxes[index], logits[index], decode, sidecar.object.classes, geometry.input_size, geometry, min_score,
            )
        else:
            rows = (boxes[index], scores[index], None if classes is None else classes[index], decode, sidecar.object.classes, geometry.input_size, geometry, min_score)
            found = decode_none(*rows) if decode.selection == "none" else decode_nms(*rows, None if packed is None else packed[0][index])
        keypoints = None
        if packed is not None:
            # The weighted merge gives the mean of a cluster, which is not a row of the model.
            xy = found["keypoints"] if "keypoints" in found else packed[0][index][found["rows"]]
            keypoints = decode_row_keypoints(xy, packed[1][index][found["rows"]], sidecar, decode, geometry)
        results.append(ObjectDetections(found["boxes"], found["scores"], found["class_indices"], keypoints))
    return results


@dataclass
class OnnxObjectDetector(GenericDetector):
    """One object model: the sidecar preprocessing, the inference and the sidecar decode (`GenericDetector`).

    `decode` replaces `object.decode` of the sidecar when the caller changes fields of it. The
    detector also runs a one-stage model with both roles: one pass gives the boxes and the keypoints.
    """

    decode: ObjectDecodeSpec | None = None

    def __post_init__(self) -> None:
        if "object_detector" not in self.sidecar.role or self.sidecar.object is None:
            raise ValueError(f"{self.sidecar.model_id} is not an object detector")
        if missing := unimplemented_sections(self.sidecar):
            raise ValueError(f"this release does not run {self.sidecar.model_id}: it has no decode for {', '.join(missing)}")
        self.sidecar.artifact(self.size, self.precision)  # an unknown size or precision is an error
        if self.decode is None:
            self.decode = self.sidecar.object.decode

    @property
    def classes(self) -> list[str | None]:
        return self.sidecar.object.classes

    def detect(
        self, images: Sequence[np.ndarray], min_score: float | int | None = None,
        timer: Callable[[str, int, int], None] | None = None,
    ) -> list[ObjectDetections]:
        """Return the detections of each image. An image is a host frame: uint8, BGR, (H, W, 3).

        `min_score` replaces `object.decode.min_score` in the last filter. `timer` is the argument of `GenericDetector._run`.
        """
        return self._run(
            images, None, lambda outputs, geometries: decode_objects(outputs, self.sidecar, self.decode, geometries, min_score) if geometries else [], timer
        )
