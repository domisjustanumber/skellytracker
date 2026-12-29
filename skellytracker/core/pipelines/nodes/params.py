"""The params models of the node types, and the constants of the pipeline graph.

Implements: pipeline.graph

There is one params model for each node type. A param group, for example ``filter``, is a nested model, or a union of
nested models with the discriminator ``method``. Each field has a description, and ``json_schema_extra`` with
``set_during_run`` (``PipelineRun.set_params`` can change the value during a run) and ``source`` (where the default
comes from).

The module imports only the standard library and pydantic.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    field_validator,
    model_serializer,
    model_validator,
)

# The port types (pipeline.graph, Fields). A `flag` is one boolean for one camera on one frame.
PORT_TYPES = ("image", "boxes", "keypoints", "flag")
# The port types of an instance port. An `@prev` input names only such a port (V-pipeline.graph-12).
INSTANCE_TYPES = ("boxes", "keypoints")
# A name of a node, a pipeline, an output, a tap, a slot or a derived point.
NAME = r"^[a-z][a-z0-9_-]*$"
# The name of a source, as `source.name` of a sidecar (V-common.identity-6 of the sidecar spec).
SOURCE_NAME = r"^[a-z0-9]+(-[a-z0-9]+)*$"
# `<node>.<port>`, with an optional `@prev`.
PORT_REF = re.compile(r"^(?P<node>[a-z][a-z0-9_-]*)\.(?P<port>[a-z][a-z0-9_]*)(?P<prev>@prev)?$")
# A point name in the graph: `<group>/<point>` (pipeline.graph, Behaviour item 7).
POINT_NAME = re.compile(r"^(?P<group>[a-z][a-z0-9_-]*)/(?P<point>[^/\s]+)$")
SEMVER = r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$"
# The reserved node id of the timing span of one frame call.
RESERVED_NODE_ID = "pipeline"
# The reserved source of the graph: the camera frame of the call, as the port `frame.image`. It is the only image port.
FRAME = "frame"
FRAME_PORTS = {"image": "image"}
# The keys of the `outputs` block and the port type of each (pipeline.outputs, V-pipeline.outputs-1 and -4).
OUTPUT_TYPES = {"wholebody": "keypoints", "holistic": "keypoints", "hands": "keypoints", "boxes": "boxes"}
# The input name of a variadic node in the reference model. Its `inputs` is a list.
VARIADIC = "*"
# The optional inputs of `merge`: each part joins `body` and gives the group of its name (ADR-9HTX item 11).
MERGE_PARTS = ("left_hand", "right_hand", "face")
# The inputs whose box a node passes to its output with its rotation (V-pipeline.outputs-5).
PASSES_BOXES = {
    "gate": ("value",), "first_of": (VARIADIC,), "union_boxes": (VARIADIC,), "hold_boxes": ("previous", "current"), "smooth_boxes": ("boxes",),
}
# The tolerance of the weight sum of a weighted derived point (sidecar spec, post.keypoint.schema).
WEIGHT_SUM_TOLERANCE = 1e-6


def param(default: Any = ..., *, description: str, set_during_run: bool, source: str, **constraints: Any) -> Any:
    """Return a pydantic field with the `set_during_run` and `source` marks of the pipeline spec."""
    return Field(default, description=description, json_schema_extra={"set_during_run": set_during_run, "source": source}, **constraints)


class Strict(BaseModel):
    """A model that refuses unknown keys, NaN and infinity."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class OnnxModelParams(Strict):
    key: str = param(
        description="The catalog key of the model, `<model_id>@<source.name>`, with an optional pin `==<version>`.",
        set_during_run=False,
        source="ADR-7NY2 item 10; ADR-88WQ item 7",
    )
    sidecar_sha256: str | None = param(
        None,
        description="The SHA-256 of the sidecar file bytes. Required in a shipped or an exported file.",
        set_during_run=False,
        source="ADR-7NY2 item 10",
        pattern=r"^[0-9a-f]{64}$",
    )
    size: str = param(description="A size key of the `sizes` of the sidecar.", set_during_run=False, source="ADR-7NY2 item 10")
    precision: Literal["fp32", "fp16"] | None = param(
        None,
        description=(
            "The precision of the artifact. Empty: the host chooses. It takes fp32 on the CPU EP, and when the size has no fp16 artifact. "
            "On a GPU EP it takes fp16, but fp32 on an EP or a GPU where it knows a fault of fp16."
        ),
        set_during_run=False,
        source="ADR-7NY2 item 10; ADR-ZDT1",
    )
    execution_provider: str | None = param(
        None,
        description="A key of the EP catalog for this node, for example `cuda`, `trt-rtx` or `cpu`. Empty: the EP of the run.",
        set_during_run=False,
        source="ADR-7NY2 item 12; ADR-9NW0 item 1",
    )
    ep_options: dict[str, str] = param(
        default_factory=dict,
        description="EP options for this node: option names and values that the EP catalog allows for its EP. Empty: the EP options of the run when the node uses the EP of the run, else none.",
        set_during_run=False,
        source="ADR-9NW0 item 2",
    )
    max_instances: int = param(
        1,
        description="The number of instance rows `I` that this node makes (object detector or one-stage model).",
        set_during_run=False,
        source="ADR-ZYS9 item 1",
        ge=1,
    )
    object_decode: dict[str, Any] = param(
        default_factory=dict,
        description="Changes of the fields of the `object.decode` block of the sidecar. The load checks each name against the sidecar.",
        set_during_run=False,
        source="ADR-7NY2 item 11; ADR-88WQ item 7",
    )
    # The allowed names are a closed list (V-node.onnx_model-7): a new name is a spec change.
    keypoint_decode: dict[Literal["clamp_keypoints", "min_crop_score"], StrictBool | StrictInt | StrictFloat] = param(
        default_factory=dict,
        description="Changes of the fields of the `keypoint.decode` block of the sidecar. It can hold `clamp_keypoints` and `min_crop_score`.",
        set_during_run=False,
        source="ADR-S1BF; ADR-7HRC",
    )
    side_from_class: dict[Literal["left", "right"], str] | None = param(
        None,
        description="The class name of the sidecar `keypoint.binary_class` that is the left side, and the one that is the right side. "
        "Present: the node sets the `side` of each row.",
        set_during_run=False,
        source="ADR-7HRC",
    )

    @model_validator(mode="after")
    def _decode_rules(self) -> OnnxModelParams:
        nms = self.object_decode.get("nms")
        if isinstance(nms, dict) and "method" in nms:
            raise ValueError("V-node.onnx_model-3: object_decode must not hold nms.method: only the sidecar gives the method")
        changes = self.keypoint_decode
        if not isinstance(changes.get("clamp_keypoints", False), bool):
            raise ValueError("V-node.onnx_model-7: the value of clamp_keypoints must be true or false")  # noqa: TRY004 - a bad value of a file
        score = changes.get("min_crop_score", 0.0)
        if isinstance(score, bool) or not (math.isfinite(score) and 0 <= score < 1):
            raise ValueError("V-node.onnx_model-7: min_crop_score must be a finite number that is >= 0 and < 1")
        if "min_crop_score" in changes:
            changes["min_crop_score"] = float(score)  # the resolved form holds a float, as each number param: 0 and 0.0 give one hash
        sides = self.side_from_class
        if sides is not None and (set(sides) != {"left", "right"} or not sides["left"] or not sides["right"] or sides["left"] == sides["right"]):
            raise ValueError("V-node.onnx_model-8: side_from_class needs the keys left and right with two different class names")
        return self

    @model_serializer(mode="wrap")
    def _no_empty_keypoint_params(self, handler: Callable[[Any], dict[str, Any]]) -> dict[str, Any]:
        """Leave out an empty `keypoint_decode` and `side_from_class`, so that the hashes of a pipeline that does not use them stay (pipeline.file, Behaviour item 8)."""
        data = handler(self)
        for name in ("keypoint_decode", "side_from_class"):
            if not getattr(self, name):
                data.pop(name, None)
        return data


class MediapipeTasksParams(Strict):
    variant: Literal["body", "hand", "face", "holistic"] = param(
        description="The Tasks landmarker: pose (`body`), hand, face or holistic.", set_during_run=False, source="ADR-V7GZ item 4; ADR-88WQ item 4"
    )
    max_instances: int = param(
        1,
        description="`num_poses`, `num_hands` or `num_faces`. Holistic is single person: 1.",
        set_during_run=False,
        source="MediaPipe `num_poses`, `num_hands`, `num_faces` (Tasks default 1); ADR-V7GZ item 4",
        ge=1,
    )
    size: Literal["lite", "full", "heavy"] = param(
        "heavy",
        description="The model size of the pose landmarker. Only the variant `body` takes it (V-node.mediapipe_tasks-2).",
        set_during_run=False,
        source="MediaPipe asset `pose_landmarker_<size>`; MediapipePoseDetectorConfig.model_complexity",
    )
    min_detection_score: float = param(
        0.5,
        description="The minimum detection score (Holistic: the pose and the face detection).",
        set_during_run=False,
        source="MediaPipe `min_*_detection_confidence` (Tasks default 0.5)",
        ge=0.0,
        le=1.0,
    )
    min_presence_score: float = param(
        0.5,
        description="The minimum presence score (Holistic: the landmark score of each part).",
        set_during_run=False,
        source="MediaPipe `min_*_presence_confidence`, Holistic `min_*_landmarks_confidence` (Tasks default 0.5)",
        ge=0.0,
        le=1.0,
    )
    min_tracking_score: float = param(
        0.5,
        description="The minimum tracking score in VIDEO mode. Holistic has no tracking option.",
        set_during_run=False,
        source="MediaPipe `min_tracking_confidence` (Tasks default 0.5)",
        ge=0.0,
        le=1.0,
    )

    @model_validator(mode="after")
    def _single_person_holistic(self) -> MediapipeTasksParams:
        if self.variant == "holistic" and self.max_instances != 1:
            raise ValueError("V-node.mediapipe_tasks-1: the variant holistic is single person; max_instances must be 1")
        return self

    @model_validator(mode="after")
    def _size_only_for_body(self) -> MediapipeTasksParams:
        if self.variant != "body" and "size" in self.model_fields_set:
            raise ValueError(f"V-node.mediapipe_tasks-2: the variant {self.variant} does not take size")
        return self

    @model_serializer(mode="wrap")
    def _no_size_of_another_variant(self, handler: Callable[[Any], dict[str, Any]]) -> dict[str, Any]:
        """Leave out `size` when the variant does not take it, so that a dump loads again (pipeline.file, Behaviour item 8)."""
        data = handler(self)
        if self.variant != "body":
            data.pop("size", None)
        return data


# A derived point: passthrough (a name), mean (a list of names) or weighted (name to weight).
Derivation = str | list[str] | dict[str, float]


def derivation_sources(derivation: Derivation) -> list[str]:
    """Return the source point names of one derivation (sidecar spec, `keypoint.derived_points`)."""
    if isinstance(derivation, str):
        return [derivation]
    return list(derivation)


class BoxesFromPointsParams(Strict):
    points: list[str | list[str]] | None = param(
        None,
        description="The points of the box. A list of names is one point with aliases: the first present name counts. "
        "Empty: each present point of the input.",
        set_during_run=False,
        source="ADR-7NY2 item 6; ADR-RA0E item 2",
        min_length=1,
    )
    derived_points: dict[str, Derivation] = param(
        default_factory=dict,
        description="Derived point name to derivation, in the map form of the sidecar `keypoint.derived_points`: passthrough, mean or weighted.",
        set_during_run=False,
        source="ADR-7NY2 item 6; ADR-88WQ item 6",
    )
    size_rule: Literal["bounds", "alignment", "box"] = param(
        "bounds",
        description="`bounds`: the box around the points, in the rotated frame. `alignment`: centre at the start point, size 2 × the distance "
        "from start to end. `box`: the centre and the size of the row of the input `boxes`.",
        set_during_run=False,
        source="MediaPipe AlignmentPointsRectsCalculator; ADR-7NY2 item 6",
    )
    alignment_start: str | None = param(
        None, description="The start point of the alignment rule.", set_during_run=False, source="ADR-7NY2 item 6"
    )
    alignment_end: str | None = param(
        None, description="The end point of the alignment rule.", set_during_run=False, source="ADR-7NY2 item 6"
    )
    target_rotation_deg: float | None = param(
        None,
        description="The rotation target in degrees. Empty: rotation `none`, an axis-aligned box.",
        set_during_run=False,
        source="MediaPipe rect rotation; ADR-7NY2 item 6",
    )
    score_threshold: float = param(
        0.0,
        description="A point counts only when its score is greater than this value.",
        set_during_run=True,
        source="ADR-7NY2 item 6; ADR-88WQ item 6",
        ge=0.0,
    )
    shift_x: float = param(0.0, description="Shift along the box x axis, in box widths.", set_during_run=True, source="MediaPipe RectTransformationCalculator default")
    shift_y: float = param(0.0, description="Shift along the box y axis, in box heights.", set_during_run=True, source="MediaPipe RectTransformationCalculator default")
    square_long: bool = param(False, description="Make the box square with its longer side.", set_during_run=True, source="MediaPipe RectTransformationCalculator default")
    expand_ratio: float = param(
        1.0, description="Multiply the width and the height by this value.", set_during_run=True,
        source="MediaPipe RectTransformationCalculator scale default; ADR-88WQ item 4", gt=0.0,
    )
    min_previous_ratio: float | None = param(
        None, description="The smallest width and height, as a part of the box of `previous_boxes`. Empty: no floor.",
        set_during_run=True, source="BBoxPolicyConfig.min_shrink_ratio_per_frame; ADR-RA0E item 3", ge=0.0, le=1.0,
    )
    min_reference_ratio: float | None = param(
        None, description="The smallest width and height, as a part of the box of `reference_boxes`. Empty: no floor.",
        set_during_run=True, source="BBoxPolicyConfig.min_detected_bbox_ratio; ADR-RA0E item 3", ge=0.0,
    )
    min_size_px: float = param(
        0.0, description="The smallest width and height, in source-image pixels.", set_during_run=True,
        source="BBoxPolicyConfig.min_bbox_size_px; ADR-RA0E item 3", ge=0.0,
    )

    @model_validator(mode="after")
    def _rules(self) -> BoxesFromPointsParams:
        no_alignment = self.alignment_start is None or self.alignment_end is None
        if self.size_rule == "alignment" and no_alignment:
            raise ValueError("V-node.boxes_from_points-1: the size rule alignment needs alignment_start and alignment_end")
        for name, derivation in self.derived_points.items():
            if re.match(NAME, name) is None:
                raise ValueError(f"V-node.boxes_from_points-3: the derived point name {name!r} is not a name")
            if not derivation_sources(derivation):
                raise ValueError(f"V-node.boxes_from_points-5: the derived point {name!r} has no source")
            if isinstance(derivation, dict) and abs(math.fsum(derivation.values()) - 1.0) > WEIGHT_SUM_TOLERANCE:
                raise ValueError(f"V-node.boxes_from_points-5: the weights of {name!r} do not sum to 1")
        if self.size_rule != "alignment" and self.target_rotation_deg is not None and no_alignment:
            raise ValueError(
                "V-node.boxes_from_points-4: the size rule bounds or box with a target rotation needs "
                "alignment_start and alignment_end"
            )
        return self


class HoldBoxesParams(Strict):
    max_rotation_deg: float = param(
        40.0, description="Keep the previous box only when the rotation differs by this much or less.", set_during_run=True,
        source="MediaPipe Holistic hand RoiTrackingCalculator (face: 15)", ge=0.0,
    )
    max_offset: float = param(
        0.2, description="The largest x and y offset, as a part of the new box size.", set_during_run=True,
        source="MediaPipe Holistic hand RoiTrackingCalculator (face: 0.1)", ge=0.0,
    )
    max_size_change: float = param(
        0.4, description="The largest width and height difference, as a part of the new box size.", set_during_run=True,
        source="MediaPipe Holistic hand RoiTrackingCalculator (face: 0.3)", ge=0.0,
    )
    keypoint_margin: float = param(
        -0.1, description="Each previous point must be inside the new box grown by this part (negative: shrunk).", set_during_run=True,
        source="MediaPipe Holistic hand RoiTrackingCalculator (face: -0.2)",
    )

    @model_validator(mode="after")
    def _margin(self) -> HoldBoxesParams:
        if self.keypoint_margin <= -1.0:
            raise ValueError("V-node.hold_boxes-1: keypoint_margin must be greater than -1")
        return self


class GateParams(Strict):
    mode: Literal["is_empty", "is_present", "score_above", "is_true", "is_false"] = param(
        description="Pass `value` when `condition` is empty, is present, or has a score greater than `threshold` (a boxes or keypoints "
        "condition), or when the flag `condition` is true or false.",
        set_during_run=False, source="ADR-7NY2 item 6; ADR-9HTX item 9",
    )
    threshold: float | None = param(
        None, description="The score threshold of the mode `score_above`.", set_during_run=True, source="ADR-7NY2 item 6; ADR-88WQ item 6",
        ge=0.0,
    )
    points: list[str] | None = param(
        None,
        description="score_above on a keypoints `condition`: the points whose scores count. Empty: each point of the row.",
        set_during_run=False,
        source="ADR-HB6X",
        min_length=1,
    )

    @model_validator(mode="after")
    def _score_params(self) -> GateParams:
        if (self.mode == "score_above") != (self.threshold is not None):
            raise ValueError("V-node.gate-1: the mode score_above needs a threshold, and the other modes have none")
        if self.points is not None and self.mode != "score_above":
            raise ValueError("V-node.gate-5: points is only for the mode score_above")
        return self


class FlagWhenParams(Strict):
    mode: Literal["is_present", "is_empty", "score_above", "count_below"] = param(
        description="The test on all present rows of `value`: `is_empty`, `is_present`, `score_above` or `count_below`.",
        set_during_run=False,
        source="ADR-9HTX item 8; ADR-1T1X",
    )
    threshold: float | None = param(
        None, description="The score threshold of the mode `score_above`.", set_during_run=True, source="ADR-9HTX item 8", ge=0.0,
    )
    points: list[str] | None = param(
        None,
        description="score_above on a keypoints `value`: the points whose scores count. Empty: each point of the row.",
        set_during_run=False,
        source="ADR-HB6X",
        min_length=1,
    )
    count: int | None = param(
        None,
        description="The row count of the mode `count_below`: the test passes when `value` has fewer present rows.",
        set_during_run=False,
        source="ADR-1T1X",
        ge=1,
    )

    @model_validator(mode="after")
    def _score_params(self) -> FlagWhenParams:
        if (self.mode == "score_above") != (self.threshold is not None):
            raise ValueError("V-node.flag_when-1: the mode score_above needs a threshold, and the other modes have none")
        if (self.mode == "count_below") != (self.count is not None):
            raise ValueError("V-node.flag_when-1: the mode count_below needs a count, and the other modes have none")
        if self.points is not None and self.mode != "score_above":
            raise ValueError("V-node.flag_when-2: points is only for the mode score_above")
        return self

    @model_serializer(mode="wrap")
    def _count_only_with_its_mode(self, handler: Callable[[Any], dict[str, Any]]) -> dict[str, Any]:
        """Leave out `count` in the other modes, so that the hashes of a pipeline from before the param stay (pipeline.file, Behaviour item 8)."""
        data = handler(self)
        if self.mode != "count_below":
            data.pop("count", None)
        return data


class UnionBoxesParams(Strict):
    keep: Literal["first", "last"] = param(
        description="The candidates that stay. `first`: each candidate of the first input, and each later candidate that overlaps "
        "no candidate that stays. `last`: each candidate that no later candidate overlaps.",
        set_during_run=False,
        source="ADR-2JKJ; MediaPipe HandAssociationCalculator (`first`) and AssociationCalculator (`last`)",
    )
    iou_threshold: float = param(
        0.5, description="Two candidates overlap when the IoU of their upright boxes is greater than this value.",
        set_during_run=True, source="ADR-2JKJ; MediaPipe hand landmarker, min_tracking_confidence", ge=0.0, le=1.0,
    )
    max_instances: int = param(
        description="The number of instance rows `I` of the output.", set_during_run=False, source="ADR-2JKJ", ge=1,
    )
    image_overlap_test: bool = param(
        description="`true`: the overlap test in each running mode. `false`: no overlap test in the running mode `image`, where each candidate stays.",
        set_during_run=False, source="ADR-2JKJ; MediaPipe hand, face and pose landmarkers, stream mode",
    )


class UniqueKeypointsParams(Strict):
    base_points: list[str] = param(
        description="Two or more point names of the input. The base length of a row is the largest distance between two of them that are not missing.",
        set_during_run=False, source="ADR-RQ86", min_length=2,
    )
    distance_ratio: float = param(
        description="A point is near when its two positions are nearer than this ratio times the larger base length of the two rows.",
        set_during_run=True, source="ADR-RQ86", gt=0.0,
    )
    min_points: int = param(
        description="A row is a duplicate only when this number of points or more are near.",
        set_during_run=False, source="ADR-RQ86", ge=1,
    )
    iou_threshold: float = param(
        description="A row is a duplicate only when the IoU of the two point boxes is greater than this value.",
        set_during_run=True, source="ADR-RQ86", ge=0.0, le=1.0,
    )

    @field_validator("base_points", mode="before")
    @classmethod
    def _two_or_more(cls, names: Any) -> Any:
        if isinstance(names, list) and len(names) < 2:  # before the length check of the field, whose error names no rule
            raise ValueError("V-node.unique_keypoints-1: base_points must hold two or more names")
        return names

    @model_validator(mode="after")
    def _check(self) -> UniqueKeypointsParams:
        if len(set(self.base_points)) != len(self.base_points):
            raise ValueError("V-node.unique_keypoints-1: base_points must hold each name one time only")
        return self


class NoParams(Strict):
    """A node type with no params."""


class AssignKeypointsParams(Strict):
    slots: dict[str, str] = param(
        description="Slot name to the target point that anchors the slot, for example `left_hand: body/left_wrist`. "
        "A slot with the name of a group of `target` replaces that group. A slot with another name adds a group.",
        set_during_run=False,
        source="ADR-KW76 items 2 and 3",
        min_length=1,
    )
    source_anchor: str = param(
        description="The point of `source` that the node compares with the slot anchors, for example `hand/root`.",
        set_during_run=False,
        source="ADR-KW76 item 6",
    )
    max_distance: float = param(
        description="The largest anchor distance, as a part of the diagonal of the box around the present points of the target row.",
        set_during_run=True,
        source="ADR-KW76 item 6",
        gt=0.0,
    )
    map: dict[str, str] = param(
        default_factory=dict,
        description="Target point to slot point `<slot>/<point>`, where `<point>` is a point of `source`. A present slot point replaces the target point.",
        set_during_run=False,
        source="ADR-KW76 item 4",
    )

    @model_validator(mode="after")
    def _slots(self) -> AssignKeypointsParams:
        for slot in self.slots:
            if re.match(NAME, slot) is None:
                raise ValueError(f"V-node.assign_keypoints-1: the slot name {slot!r} is not a name")
        for target, column in self.map.items():
            match = POINT_NAME.match(column)
            if match is None or match["group"] not in self.slots:
                raise ValueError(f"V-node.assign_keypoints-2: map {target!r}: {column!r} is not a slot point `<slot>/<point>`")
        return self


class AssociateParams(Strict):
    iou_weight: float = param(
        0.5, description="The weight of the box cost in the match cost.", set_during_run=False,
        source="upstream `MultiPersonTrackingConfig.iou_weight`", ge=0.0,
    )
    keypoint_weight: float = param(
        0.5, description="The weight of the point cost in the match cost.", set_during_run=False,
        source="upstream `MultiPersonTrackingConfig.keypoint_weight`", ge=0.0,
    )
    max_match_cost: float = param(
        0.8, description="A pair with a higher cost does not match.", set_during_run=False,
        source="upstream `MultiPersonTrackingConfig.max_match_cost`", ge=0.0, le=1.0,
    )
    max_age: int = param(
        10, description="A track with no match on more than this many frames in a row ends.", set_during_run=False,
        source="upstream `MultiPersonTrackingConfig.max_age`", ge=0,
    )
    keypoint_min_score: float = param(
        0.3, description="The point cost uses a point only when its score is at least this value in the track and in the row.",
        set_during_run=False, source="upstream `keypoint_distance_cost_matrix(confidence_threshold=0.3)`", ge=0.0, le=1.0,
    )
    keypoint_distance_px: float = param(
        200.0, description="The mean point distance, in pixels, that gives the point cost 1.", set_during_run=False,
        source="upstream `keypoint_distance_cost_matrix(normalization_px=200.0)`", gt=0.0,
    )
    predict_max_gap_ms: float = param(
        500.0, description="The node predicts the position of a track only when its last match is at most this many milliseconds old.",
        set_during_run=False, source="upstream `HandTrack.predicted`", ge=0.0,
    )
    side_vote_frames: int = param(
        5, description="The side of a track is the most common side of its last this-many matches. 1: the side of the frame.",
        set_during_run=False, source="upstream `HandTrack.sides` (`deque(maxlen=5)`)", ge=1,
    )

    @model_validator(mode="after")
    def _weights(self) -> AssociateParams:
        if not self.iou_weight + self.keypoint_weight > 0:
            raise ValueError("V-node.associate-1: iou_weight + keypoint_weight must be greater than 0")
        return self


class MergeParams(Strict):
    format: Literal["wholebody", "holistic"] = param(
        description="The layout of groups of the output. `wholebody`: `body`, `feet`, `face`, `left_hand`, `right_hand`, as "
        "`COCO_WholeBody`. `holistic`: `body`, `right_hand`, `left_hand`, `face`, as MediaPipe Holistic.",
        set_during_run=False,
        source="ADR-9HTX item 11",
    )
    map: dict[str, str] = param(
        default_factory=dict,
        description="Output point to part point `<part>/<point>`, for example `body/left_wrist: left_hand/root`. "
        "A present part point replaces the output point.",
        set_during_run=False,
        source="ADR-9HTX item 11",
    )

    @model_validator(mode="after")
    def _map(self) -> MergeParams:
        for point, part in self.map.items():
            match = POINT_NAME.match(part)
            if match is None or match["group"] not in MERGE_PARTS:
                raise ValueError(f"V-node.merge-9: map {point!r}: {part!r} is not a part point `<part>/<point>` of {', '.join(MERGE_PARTS)}")
        return self


class SmoothKeypointScoresParams(Strict):
    period_frames: int = param(
        description="The blending period, in frames on which the point has a measurement. "
        "The weight of the new score is `1 / (1 + period_frames)`.",
        set_during_run=True, source="ADR-PZ7S", ge=1,
    )


class OneEuroKeypointFilter(Strict):
    method: Literal["one_euro"] = param(description="The filter method.", set_during_run=False, source="KeypointSmoothingConfig.kind; ADR-HB6X")
    min_cutoff: float = param(1.0, description="one_euro: the minimum cutoff frequency, in Hz.", set_during_run=True, source="KeypointSmoothingConfig", gt=0.0)
    beta: float = param(
        0.0, description="one_euro: the speed coefficient, in Hz per px/s, or in Hz per box size per second with `speed_unit: box`.",
        set_during_run=True, source="KeypointSmoothingConfig", ge=0.0,
    )
    d_cutoff: float = param(1.0, description="one_euro: the cutoff frequency of the derivative, in Hz.", set_during_run=True, source="KeypointSmoothingConfig", gt=0.0)
    derivative_from: Literal["estimate", "input"] = param(
        "estimate", description="one_euro: the previous value of the speed. `estimate`: the filtered estimate. `input`: the input position of the last detection.",
        set_during_run=False, source="ADR-Z1QA",
    )
    speed_unit: Literal["px", "box"] = param(
        "px", description="one_euro: the unit of the speed. `px`: pixels per second. `box`: box sizes per second, with the size of the row of the input `boxes`.",
        set_during_run=False, source="ADR-Z1QA",
    )

    @model_serializer(mode="wrap")
    def _no_default_speed_params(self, handler: Callable[[Any], dict[str, Any]]) -> dict[str, Any]:
        """Leave out `derivative_from` and `speed_unit` with their defaults, so that the hashes of a pipeline from before the params stay (pipeline.file, Behaviour item 8)."""
        data = handler(self)
        for name, default in (("derivative_from", "estimate"), ("speed_unit", "px")):
            if getattr(self, name) == default:
                data.pop(name, None)
        return data


class KalmanKeypointFilter(Strict):
    method: Literal["kalman"] = param(description="The filter method.", set_during_run=False, source="KeypointSmoothingConfig.kind; ADR-HB6X")
    process_noise_pos: float = param(
        30.0, description="kalman: the process noise of the position, in px² per second.", set_during_run=True,
        source="KalmanKeypointSmoothingConfig (1 px² per frame at 30 fps)", gt=0.0,
    )
    process_noise_vel: float = param(
        2700.0, description="kalman: the process noise of the velocity, in (px/s)² per second.", set_during_run=True,
        source="KalmanKeypointSmoothingConfig (0.1 (px/frame)² per frame at 30 fps)", gt=0.0,
    )
    measurement_noise: float = param(10.0, description="kalman: the measurement noise, in px².", set_during_run=True, source="KalmanKeypointSmoothingConfig", gt=0.0)


class SmoothKeypointsParams(Strict):
    filter: OneEuroKeypointFilter | KalmanKeypointFilter = param(
        default_factory=lambda: OneEuroKeypointFilter(method="one_euro"),
        description="The filter: its `method` and the params of that method.", set_during_run=True, source="ADR-HB6X", discriminator="method",
    )
    max_gap_ms: float | None = param(
        None, description="Hold the last value of a missing point for this many milliseconds after its last detection. Empty: no hold.",
        set_during_run=False, source="KeypointSmoothingConfig.max_gap_frames", gt=0.0,
    )
    max_velocity: float | None = param(
        None, description="Refuse a point that moves faster than this many pixels per second since its last detection. Empty: accept each point.",
        set_during_run=True, source="KeypointSmoothingConfig", gt=0.0,
    )
    reset_after_ms: float | None = param(
        None, description="Clear the filter state of a row after this many milliseconds with no valid point. Empty: no reset.",
        set_during_run=False, source="KeypointResetPolicyConfig", gt=0.0,
    )
    filter_z: StrictBool = param(
        False, description="Filter the z of each point as a third axis. `false`: the node does not filter z.",
        set_during_run=False, source="ADR-Z1QA",
    )

    @model_serializer(mode="wrap")
    def _no_default_filter_z(self, handler: Callable[[Any], dict[str, Any]]) -> dict[str, Any]:
        """Leave out `filter_z: false`, so that the hashes of a pipeline from before the param stay (pipeline.file, Behaviour item 8)."""
        data = handler(self)
        if not self.filter_z:
            data.pop("filter_z", None)
        return data


class OneEuroBoxFilter(Strict):
    method: Literal["one_euro"] = param(description="The filter method.", set_during_run=False, source="ADR-RA0E item 5; ADR-HB6X")
    min_cutoff: float = param(
        3.0, description="one_euro: the minimum cutoff frequency, in Hz.", set_during_run=True,
        source="BBoxSmoothingConfig.min_cutoff of the branch sfn26; ADR-RA0E item 5", gt=0.0,
    )
    beta: float = param(
        0.02, description="one_euro: the speed coefficient, in Hz per px/s.", set_during_run=True,
        source="BBoxSmoothingConfig.beta of the branch sfn26; ADR-RA0E item 5", ge=0.0,
    )
    d_cutoff: float = param(
        1.0, description="one_euro: the cutoff frequency of the derivative, in Hz.", set_during_run=True,
        source="BBoxSmoothingConfig.d_cutoff of the branch sfn26; ADR-RA0E item 5", gt=0.0,
    )


class SmoothBoxesParams(Strict):
    filter: OneEuroBoxFilter = param(
        default_factory=lambda: OneEuroBoxFilter(method="one_euro"),
        description="The filter: its `method` and the params of that method.", set_during_run=True, source="ADR-HB6X",
    )
    reset_after_ms: float = param(
        500.0,
        description="Start the filter again when the time since the last box of the row is more than this many milliseconds.",
        set_during_run=False, source="BBoxSmoothingConfig.reset_after_seconds of the branch sfn26; ADR-RA0E item 5", gt=0.0,
    )


class MinKeypointScoreCheck(Strict):
    check: Literal["min_keypoint_score"] = Field(description="Fails when the mean score of the valid points is too low.")
    threshold: float = Field(0.3, description="The lowest mean score that passes.", ge=0.0)


class KeypointsWithinBboxRatioCheck(Strict):
    check: Literal["keypoints_within_bbox_ratio"] = Field(description="Fails when too few of the valid points are inside the box.")
    threshold: float = Field(0.5, description="The lowest part of the valid points inside the box that passes.", ge=0.0)


class BboxAreaCollapseCheck(Strict):
    check: Literal["bbox_area_collapse"] = Field(description="Fails when the box around the points is much smaller than the box.")
    min_area_ratio: float = Field(0.25, description="The lowest ratio of the two areas that passes.", ge=0.0)
    expand_ratio: float = Field(1.10, description="Multiplies the width and the height of the box around the points.", gt=0.0)
    min_score: float = Field(0.0, description="Only a point with this score or more counts. 0: each valid point counts.", ge=0.0)


class BoxMissingCheck(Strict):
    check: Literal["box_missing"] = Field(description="Fails when the row of `previous_boxes` is missing.")


FitnessCheck = Annotated[
    MinKeypointScoreCheck | KeypointsWithinBboxRatioCheck | BboxAreaCollapseCheck | BoxMissingCheck, Field(discriminator="check")
]


class RedetectTriggerParams(Strict):
    max_frames_without_redetect: int = param(
        description="The maximum number of frames from one detection request to the next. A fitness check can ask earlier. 1: ask on each frame.",
        set_during_run=True, source="BBoxPolicyConfig.redetect_interval; ADR-HB6X", ge=1,
    )
    fitness_checks: list[FitnessCheck] = param(
        default_factory=list, description="Checks on the previous frame that ask for a new detection.", set_during_run=False,
        source="BBoxPolicyConfig.fitness_checks",
    )
