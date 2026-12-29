"""Tests for the glue node types of the pipeline spec.

The vector cases of each node run in the suite ``tracker-pipelines`` (``skellytracker/tests/test_skellyspecs.py``). These tests check the load
rules of ``output_info``, the fixed shapes and the padding rows, the ``instance_score`` copy rules
and that no call changes an input or a state in place.
"""
from __future__ import annotations

import copy
import dataclasses
import math
from typing import Any

import numpy as np
import pytest

from skellytracker.core.pipelines._runtime.context import FrameContext
from skellytracker.core.pipelines.nodes.boxes import (
    boxes_from_points as node_boxes_from_points,
)
from skellytracker.core.pipelines.nodes.boxes import (
    hold_boxes as node_hold_boxes,
)
from skellytracker.core.pipelines.nodes.boxes import (
    smooth_boxes as node_smooth_boxes,
)
from skellytracker.core.pipelines.nodes.boxes import (
    union_boxes as node_union_boxes,
)
from skellytracker.core.pipelines.nodes.flow import (
    first_of as node_first_of,
)
from skellytracker.core.pipelines.nodes.flow import (
    flag_when as node_flag_when,
)
from skellytracker.core.pipelines.nodes.flow import (
    gate as node_gate,
)
from skellytracker.core.pipelines.nodes.flow import (
    redetect_trigger as node_redetect_trigger,
)
from skellytracker.core.pipelines.nodes.keypoints import (
    assign_keypoints as node_assign_keypoints,
)
from skellytracker.core.pipelines.nodes.keypoints import (
    merge as node_merge,
)
from skellytracker.core.pipelines.nodes.keypoints import (
    smooth_keypoint_scores as node_smooth_keypoint_scores,
)
from skellytracker.core.pipelines.nodes.keypoints import (
    smooth_keypoints as node_smooth_keypoints,
)
from skellytracker.core.pipelines.nodes.keypoints import (
    unique_keypoints as node_unique_keypoints,
)
from skellytracker.core.pipelines.nodes.params import (
    AssignKeypointsParams,
    BoxesFromPointsParams,
    FlagWhenParams,
    GateParams,
    HoldBoxesParams,
    MergeParams,
    NoParams,
    RedetectTriggerParams,
    SmoothBoxesParams,
    SmoothKeypointScoresParams,
    SmoothKeypointsParams,
    UnionBoxesParams,
    UniqueKeypointsParams,
)
from skellytracker.core.pipelines.values import (
    Group,
    InstanceBoxes,
    InstanceKeypoints,
    PortInfo,
)

BODY = ("body/left_wrist", "body/right_wrist", "body/nose")
HAND = ("hand/root", "hand/tip")
# A small layout of `merge`: the groups body, left_hand and face.
LAYOUT = PortInfo(
    "keypoints", point_names=("body/left_wrist", "body/right_wrist", "body/nose", "left_hand/wrist", "face/chin"),
    groups=(Group("body", 0, 3, "Layout"), Group("left_hand", 3, 1, "Layout"), Group("face", 4, 1, "Layout")),
)


def frame(index: int = 0, mode: str = "video") -> FrameContext:
    return FrameContext(index, None if mode == "image" else index * 40.0, 640, 480, mode)


def kp_info(names: tuple[str, ...], rows: int = 2, source: str = "person", geometry: str = "2d", **facts: Any) -> PortInfo:
    groups: list[Group] = []
    for column, name in enumerate(names):
        group = name.partition("/")[0]
        if groups and groups[-1].name == group:
            groups[-1] = Group(group, groups[-1].start, groups[-1].count + 1, None)
        else:
            groups.append(Group(group, column, 1, None))
    return PortInfo(
        "keypoints", max_instances=rows, instance_source=source, point_names=names, groups=tuple(groups), geometry=geometry, **facts
    )


def boxes_info(rows: int = 2, source: str = "person") -> PortInfo:
    return PortInfo("boxes", max_instances=rows, instance_source=source)


def kp(names: tuple[str, ...], rows: list[Any], scores: list[float] | None = None) -> InstanceKeypoints:
    """A value from rows of [x, y] points. A row of None is a padding row."""
    out = InstanceKeypoints.empty(names, len(rows))
    for i, row in enumerate(rows):
        if row is not None:
            out.xy[i], out.score[i], out.raw_score[i], out.present[i] = row, 0.9, 0.9, True
            out.instance_score[i] = 0.8 if scores is None else scores[i]
    return out


def boxes(rows: list[Any], scores: list[float] | None = None) -> InstanceBoxes:
    out = InstanceBoxes.empty(len(rows))
    for i, row in enumerate(rows):
        if row is not None:
            out.boxes[i], out.present[i] = row, True
            out.instance_score[i] = 0.7 if scores is None else scores[i]
    return out


def same(a: Any, b: Any) -> bool:
    """Return true when two values or states are equal. NaN equals NaN."""
    if dataclasses.is_dataclass(a) and not isinstance(a, type):
        return type(a) is type(b) and all(same(getattr(a, f.name), getattr(b, f.name)) for f in dataclasses.fields(a))
    if isinstance(a, np.ndarray):
        return isinstance(b, np.ndarray) and a.dtype == b.dtype and np.array_equal(a, b, equal_nan=a.dtype.kind == "f")
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return type(a) is type(b) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    return a == b or (isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b))


def is_padding(value: Any, row: int) -> bool:
    """Return true when one row of an instance value has the padding values of pipeline.outputs."""
    if value.present[row]:
        return False
    if isinstance(value, InstanceKeypoints):
        return bool(
            np.isnan(value.xy[row]).all() and (value.z is None or np.isnan(value.z[row]).all()) and (value.score[row] == 0).all()
            and (value.raw_score[row] == 0).all()
            and value.instance_score[row] == 0 and value.track_ids[row] == -1
        )
    return bool(
        np.isnan(value.boxes[row]).all() and value.instance_score[row] == 0 and value.class_index[row] == -1 and value.track_ids[row] == -1
    )


def crop_only(info: PortInfo, *names: str) -> PortInfo:
    """Return `info` with the groups `names` crop-only: each group for no name."""
    return dataclasses.replace(info, groups=tuple(
        dataclasses.replace(group, crop_only=not names or group.name in names) for group in info.groups
    ))


def refuses(rule: str, call: Any, *args: Any, **kwargs: Any) -> None:
    with pytest.raises(ValueError, match=rf"^{rule}:"):
        call(*args, **kwargs)


# ---------------------------------------------------------------------------------------------
# One scenario for each node: row 0 is present and row 1 is a padding row, on two frames
# ---------------------------------------------------------------------------------------------


@dataclasses.dataclass
class Scenario:
    module: Any
    params: Any
    infos: Any
    frames: list[Any]
    """The inputs of each frame."""
    output: str
    extra: tuple[Any, ...] = ()
    """More arguments of `output_info`. `prepare` takes the first `prepare_extra` of them."""
    prepare_extra: int = 99

    def plan(self) -> tuple[Any, Any]:
        outputs, _ = self.module.output_info("node", self.params, self.infos, *self.extra)
        prepare = getattr(self.module, "prepare", None)
        return outputs, None if prepare is None else prepare("node", self.params, self.infos, outputs, *self.extra[: self.prepare_extra])

    def run(self) -> list[Any]:
        _, plan = self.plan()
        state, results = None, []
        for index, inputs in enumerate(self.frames):
            result, state = self.module.run(self.params, inputs, state, frame(index), plan)
            results.append(result[self.output])
        return results


def body(dx: float = 0.0, scores: list[float] | None = None) -> InstanceKeypoints:
    return kp(BODY, [[[100 + dx, 100], [200 + dx, 100], [150 + dx, 50]], None], scores)


def scenarios() -> dict[str, Scenario]:
    box, moved = [100, 100, 50, 80, 0.0], [104, 98, 55, 77, 0.0]
    hands = kp(HAND, [[[205, 110], [210, 130]], [[95, 105], [90, 125]]], [0.3, 0.4])
    return {
        "boxes_from_points": Scenario(
            node_boxes_from_points, BoxesFromPointsParams(min_previous_ratio=0.5), {"keypoints": kp_info(BODY), "previous_boxes": boxes_info()},
            [{"keypoints": body(), "previous_boxes": boxes([None, None])}, {"keypoints": body(5), "previous_boxes": boxes([box, None])}],
            "boxes",
        ),
        "hold_boxes": Scenario(
            node_hold_boxes, HoldBoxesParams(),
            {"previous": boxes_info(), "current": boxes_info(), "previous_keypoints": kp_info(BODY)},
            [
                {"previous": boxes([None, None]), "current": boxes([box, None]), "previous_keypoints": kp(BODY, [None, None])},
                {"previous": boxes([moved, moved], [0.9, 0.9]), "current": boxes([box, None]), "previous_keypoints": kp(BODY, [None, None])},
            ],
            "boxes",
        ),
        "gate": Scenario(
            node_gate, GateParams(mode="is_present"), {"value": boxes_info(), "condition": kp_info(BODY)},
            [{"value": boxes([box, moved]), "condition": body()}, {"value": boxes([box, None]), "condition": body(5)}], "value",
        ),
        "first_of": Scenario(
            node_first_of, NoParams(), [boxes_info(), boxes_info()],
            [[boxes([None, None]), boxes([box, None])], [boxes([moved, None]), boxes([box, None])]], "value",
        ),
        "merge": Scenario(
            node_merge, MergeParams(format="wholebody"), {"body": kp_info(BODY), "left_hand": kp_info(HAND)},
            [{"body": body(), "left_hand": kp(HAND, [None, None])}, {"body": body(5), "left_hand": kp(HAND, [[[95, 105], [90, 125]], None])}],
            "keypoints", (None, LAYOUT, {}), prepare_extra=1,
        ),
        "assign_keypoints": Scenario(
            node_assign_keypoints,
            AssignKeypointsParams(slots={"right_hand": "body/right_wrist", "left_hand": "body/left_wrist"}, source_anchor="hand/root", max_distance=1.0),
            {"target": kp_info(BODY), "source": kp_info(HAND, source="hands")},
            [{"target": body(), "source": kp(HAND, [None, None])}, {"target": body(), "source": hands}], "keypoints",
        ),
        "smooth_keypoints": Scenario(
            node_smooth_keypoints, SmoothKeypointsParams(max_gap_ms=100.0), {"keypoints": kp_info(BODY)},
            [{"keypoints": body()}, {"keypoints": body(5)}, {"keypoints": kp(BODY, [None, None])}], "keypoints",
        ),
        "smooth_keypoint_scores": Scenario(
            node_smooth_keypoint_scores, SmoothKeypointScoresParams(period_frames=9), {"keypoints": kp_info(BODY)},
            [{"keypoints": body()}, {"keypoints": dataclasses.replace(body(5), score=body(5).score / 2)}], "keypoints",
        ),
        "unique_keypoints": Scenario(
            node_unique_keypoints, UniqueKeypointsParams(base_points=list(BODY), distance_ratio=0.2, min_points=3, iou_threshold=0.2),
            {"keypoints": kp_info(BODY)}, [{"keypoints": body()}, {"keypoints": body(5)}], "keypoints",
        ),
        "smooth_boxes": Scenario(
            node_smooth_boxes, SmoothBoxesParams(), {"boxes": boxes_info()},
            [{"boxes": boxes([box, None])}, {"boxes": boxes([moved, None])}], "boxes",
        ),
    }


NAMES = sorted(scenarios())


@pytest.mark.parametrize("name", NAMES)
def test_each_frame_has_the_rows_of_the_output_port_and_padding_rows(name: str) -> None:
    scenario = scenarios()[name]
    outputs, _ = scenario.plan()
    info = outputs[scenario.output]
    for value in scenario.run():
        assert len(value.present) == info.max_instances == 2
        assert value.present[0] and is_padding(value, 1)
        if isinstance(value, InstanceKeypoints):
            assert value.point_names == info.point_names
            assert value.xy.shape == (2, len(info.point_names), 2) and value.z is None and value.score.shape == (2, len(info.point_names))
        elif isinstance(value, InstanceBoxes):
            assert value.boxes.shape == (2, 5)


@pytest.mark.parametrize("name", NAMES)
def test_a_call_changes_no_input_and_no_state_in_place(name: str) -> None:
    scenario = scenarios()[name]
    _, plan = scenario.plan()
    state = None
    for index, inputs in enumerate(scenario.frames):
        inputs_before, state_before = copy.deepcopy(inputs), copy.deepcopy(state)
        _, new_state = scenario.module.run(scenario.params, inputs, state, frame(index), plan)
        assert same(inputs, inputs_before)
        assert same(state, state_before)
        state = new_state


@pytest.mark.parametrize("name", ["smooth_keypoints", "smooth_keypoint_scores", "smooth_boxes"])
def test_a_temporal_node_keeps_a_state_and_none_in_the_running_mode_image(name: str) -> None:
    scenario = scenarios()[name]
    result, state = scenario.module.run(scenario.params, scenario.frames[0], None, frame(), None)
    assert state is not None
    result, state = scenario.module.run(scenario.params, scenario.frames[0], None, frame(mode="image"), None)
    assert state is None and result[scenario.output] is scenario.frames[0][scenario.output]


def test_each_module_names_the_empty_inputs_that_it_reads() -> None:
    assert node_gate.READS_EMPTY == {"condition"}
    assert node_first_of.READS_EMPTY == {"*"}
    assert node_hold_boxes.READS_EMPTY == {"previous"}
    assert node_assign_keypoints.READS_EMPTY == {"source"}
    assert node_merge.READS_EMPTY == frozenset()
    assert node_flag_when.READS_EMPTY == {"value"}
    assert node_smooth_keypoints.READS_EMPTY == {"keypoints"}
    assert node_smooth_boxes.READS_EMPTY == {"boxes"}
    assert node_boxes_from_points.READS_EMPTY == frozenset() == node_redetect_trigger.READS_EMPTY


# ---------------------------------------------------------------------------------------------
# boxes_from_points
# ---------------------------------------------------------------------------------------------


def test_v_node_boxes_from_points_2_a_name_must_be_a_point_of_the_input_or_a_derived_point() -> None:
    infos = {"keypoints": kp_info(BODY)}
    refuses("V-node.boxes_from_points-2", node_boxes_from_points.output_info, "n", BoxesFromPointsParams(points=["body/elbow"]), infos)
    refuses(
        "V-node.boxes_from_points-2", node_boxes_from_points.output_info, "n",
        BoxesFromPointsParams(points=["mid"], derived_points={"mid": ["body/nose", "body/elbow"]}), infos,
    )
    params = BoxesFromPointsParams(
        points=["mid", ["body/right_wrist", "body/nose"]], derived_points={"mid": ["body/nose", "body/left_wrist"]},
        size_rule="alignment", alignment_start="body/nose", alignment_end="mid",
    )
    outputs, warnings = node_boxes_from_points.output_info("n", params, infos)
    assert warnings == [] and outputs["boxes"] == PortInfo("boxes", max_instances=2, instance_source="person")


def test_v_node_boxes_from_points_6_a_floor_ratio_needs_its_input() -> None:
    infos = {"keypoints": kp_info(BODY)}
    refuses("V-node.boxes_from_points-6", node_boxes_from_points.output_info, "n", BoxesFromPointsParams(min_previous_ratio=0.5), infos)
    refuses("V-node.boxes_from_points-6", node_boxes_from_points.output_info, "n", BoxesFromPointsParams(min_reference_ratio=0.5), infos)


@pytest.mark.parametrize("port", ["previous_boxes", "reference_boxes"])
@pytest.mark.parametrize("other", [boxes_info(rows=1), boxes_info(source="hands")])
def test_v_node_boxes_from_points_7_a_floor_input_has_the_source_and_the_rows_of_keypoints(port: str, other: PortInfo) -> None:
    refuses("V-node.boxes_from_points-7", node_boxes_from_points.output_info, "n", BoxesFromPointsParams(), {"keypoints": kp_info(BODY), port: other})


def box_of(params: BoxesFromPointsParams, inputs: dict[str, Any]) -> InstanceBoxes:
    plan = node_boxes_from_points.prepare("n", params, {"keypoints": kp_info(BODY)}, {})
    return node_boxes_from_points.run(params, inputs, None, frame(), plan)[0]["boxes"]


def test_boxes_from_points_copies_the_instance_score_of_the_keypoints_row() -> None:
    keypoints = kp(BODY, [[[1, 2], [3, 4], [5, 6]], [[1, 2], [np.nan, np.nan], [5, 6]]], [0.8, 0.6])
    params = BoxesFromPointsParams(points=["body/right_wrist"])
    out = box_of(params, {"keypoints": keypoints})
    assert out.instance_score.tolist() == [0.8, 0.0] and out.present.tolist() == [True, False] and is_padding(out, 1)


def test_boxes_from_points_reads_a_param_that_a_run_can_set_at_each_call() -> None:
    inputs = {"keypoints": body()}
    wide = box_of(BoxesFromPointsParams(expand_ratio=2.0), inputs)
    assert wide.boxes[0].tolist() == [150.0, 75.0, 200.0, 100.0, 0.0]


# ---------------------------------------------------------------------------------------------
# hold_boxes
# ---------------------------------------------------------------------------------------------


def test_v_node_hold_boxes_2_the_inputs_have_the_same_number_of_rows() -> None:
    refuses("V-node.hold_boxes-2", node_hold_boxes.output_info, "n", HoldBoxesParams(), {"previous": boxes_info(rows=1), "current": boxes_info()})
    infos = {"previous": boxes_info(), "current": boxes_info(), "previous_keypoints": kp_info(BODY, rows=3)}
    refuses("V-node.hold_boxes-2", node_hold_boxes.output_info, "n", HoldBoxesParams(), infos)


def test_v_node_hold_boxes_3_the_inputs_have_the_instance_source_of_current() -> None:
    refuses("V-node.hold_boxes-3", node_hold_boxes.output_info, "n", HoldBoxesParams(), {"previous": boxes_info(source="hands"), "current": boxes_info()})
    infos = {"previous": boxes_info(), "current": boxes_info(), "previous_keypoints": kp_info(BODY, source="hands")}
    refuses("V-node.hold_boxes-3", node_hold_boxes.output_info, "n", HoldBoxesParams(), infos)
    outputs, _ = node_hold_boxes.output_info("n", HoldBoxesParams(), {"previous": boxes_info(), "current": boxes_info()})
    assert outputs["boxes"] == boxes_info()


def test_hold_boxes_keeps_the_instance_score_of_a_kept_previous_row() -> None:
    previous = boxes([[104, 98, 55, 47, 0.0], [300, 300, 50, 50, 0.0]], [0.9, 0.9])
    current = boxes([[100, 100, 50, 50, 0.0], [100, 100, 50, 50, 0.0]], [0.6, 0.7])
    out = node_hold_boxes.run(HoldBoxesParams(), {"previous": previous, "current": current}, None, frame())[0]["boxes"]
    assert out.instance_score.tolist() == [0.9, 0.7]
    assert out.boxes.tolist() == [[104, 98, 55, 47, 0], [100, 100, 50, 50, 0]]


# ---------------------------------------------------------------------------------------------
# gate
# ---------------------------------------------------------------------------------------------


def test_v_node_gate_2_score_above_needs_a_condition_with_a_score() -> None:
    params = GateParams(mode="score_above", threshold=0.5)
    refuses("V-node.gate-2", node_gate.output_info, "n", params, {"value": boxes_info(), "condition": PortInfo("flag")})
    for scored in (kp_info(BODY), boxes_info()):
        outputs, _ = node_gate.output_info("n", params, {"value": boxes_info(), "condition": scored})
        assert outputs["value"] == boxes_info()


def test_v_node_gate_3_two_instance_ports_have_the_same_number_of_rows() -> None:
    params = GateParams(mode="is_present")
    refuses("V-node.gate-3", node_gate.output_info, "n", params, {"value": boxes_info(rows=2), "condition": kp_info(BODY, rows=1)})
    node_gate.output_info("n", params, {"value": boxes_info(rows=1), "condition": kp_info(BODY, rows=1)})


def test_v_node_gate_3_two_instance_ports_with_more_than_one_row_have_one_instance_source() -> None:
    params = GateParams(mode="is_present")
    previous = {"value": boxes_info(rows=2), "condition": kp_info(BODY, rows=2, source="person@prev")}
    refuses("V-node.gate-3", node_gate.output_info, "n", params, previous)
    node_gate.output_info("n", params, {"value": boxes_info(rows=1), "condition": kp_info(BODY, rows=1, source="hands")})


def gate(params: GateParams, value: Any, condition: Any, value_info: PortInfo, condition_info: PortInfo) -> Any:
    infos = {"value": value_info, "condition": condition_info}
    outputs, _ = node_gate.output_info("n", params, infos)
    return node_gate.run(params, {"value": value, "condition": condition}, None, frame(), node_gate.prepare("n", params, infos, outputs))[0]["value"]


def test_v_node_gate_2_and_4_a_flag_condition_takes_only_is_true_and_is_false() -> None:
    for mode in ("is_true", "is_false"):
        refuses("V-node.gate-4", node_gate.output_info, "n", GateParams(mode=mode), {"value": boxes_info(), "condition": kp_info(BODY)})
        node_gate.output_info("n", GateParams(mode=mode), {"value": boxes_info(), "condition": PortInfo("flag")})
    for mode in ("is_empty", "is_present"):
        refuses("V-node.gate-2", node_gate.output_info, "n", GateParams(mode=mode), {"value": boxes_info(), "condition": PortInfo("flag")})
    refuses("V-node.gate-2", node_gate.output_info, "n", GateParams(mode="score_above", threshold=0.5), {"value": boxes_info(), "condition": PortInfo("flag")})


def test_gate_on_a_flag_passes_the_value_unchanged_or_gives_the_empty_value() -> None:
    value = boxes([[5.0, 5, 10, 10, 0]], [0.9])
    for mode, flag, passes in (("is_true", True, True), ("is_true", False, False), ("is_false", False, True), ("is_false", True, False)):
        out = gate(GateParams(mode=mode), value, flag, boxes_info(), PortInfo("flag"))
        assert (out is value) if passes else not out.present.any(), (mode, flag)


def test_gate_keeps_the_rows_of_a_boxes_value_with_their_class_index_and_tests_their_instance_score() -> None:
    boxes = InstanceBoxes(
        np.array([[5.0, 5, 10, 10, 0], [12.5, 12.5, 15, 15, 0]]), np.array([0.9, 0.4]), np.array([3, 1]), np.array([True, True]), np.array([-1, -1])
    )
    out = gate(GateParams(mode="score_above", threshold=0.5), boxes, boxes, boxes_info(), boxes_info())
    assert out.class_index.tolist() == [3, -1] and out.instance_score.tolist() == [0.9, 0.0] and is_padding(out, 1)
    assert gate(GateParams(mode="is_true"), boxes, True, boxes_info(), PortInfo("flag")) is boxes


def test_gate_copies_the_instance_score_of_the_value_row() -> None:
    value = boxes([[1, 2, 3, 4, 0.0], [5, 6, 7, 8, 0.0]], [0.6, 0.5])
    out = gate(GateParams(mode="is_present"), value, body(), boxes_info(), kp_info(BODY))
    assert out.instance_score.tolist() == [0.6, 0.0]
    one_test = gate(GateParams(mode="is_false"), value, False, boxes_info(rows=2), PortInfo("flag"))
    assert one_test is value
    blocked = gate(GateParams(mode="is_true"), value, False, boxes_info(rows=2), PortInfo("flag"))
    assert same(blocked, InstanceBoxes.empty(2))


def test_gate_reads_the_threshold_at_each_call() -> None:
    value, condition = boxes([[1, 2, 3, 4, 0.0], None]), body()
    assert gate(GateParams(mode="score_above", threshold=0.5), value, condition, boxes_info(), kp_info(BODY)).present.tolist() == [True, False]
    assert gate(GateParams(mode="score_above", threshold=0.95), value, condition, boxes_info(), kp_info(BODY)).present.tolist() == [False, False]


# ---------------------------------------------------------------------------------------------
# union_boxes
# ---------------------------------------------------------------------------------------------


def test_v_node_union_boxes_1_the_inputs_with_class_names_have_equal_class_names() -> None:
    params = UnionBoxesParams(keep="first", image_overlap_test=True, max_instances=3)
    palm, fist = (dataclasses.replace(boxes_info(source="palm"), class_names=(name,)) for name in ("palm", "fist"))
    refuses("V-node.union_boxes-1", node_union_boxes.output_info, "n", params, [palm, fist])
    # The node is its own instance source. An input with no class names does not count.
    outputs, _ = node_union_boxes.output_info("n", params, [boxes_info(rows=1, source="n@prev"), palm])
    assert outputs["boxes"] == PortInfo("boxes", max_instances=3, instance_source="n", class_names=("palm",))
    assert node_union_boxes.output_info("n", params, [boxes_info()])[0]["boxes"].class_names is None


def test_union_boxes_copies_each_row_value_and_changes_no_input() -> None:
    old, new = boxes([[100.0, 100, 100, 100, 0.25], [400, 100, 100, 100, 0]], [0.6, 0.7]), boxes([None, [125.0, 100, 100, 100, 0.5]], [0, 0.9])
    old.track_ids[:], new.class_index[1] = [3, 5], 0
    before = copy.deepcopy([old, new])
    params = UnionBoxesParams(keep="first", image_overlap_test=True, max_instances=3)
    out = node_union_boxes.run(params, [old, new], None, frame())[0]["boxes"]
    assert same([old, new], before)
    # The new row overlaps row 0 of the old value, so it goes, and the two old rows stay.
    assert out.boxes[:2].tolist() == [[100, 100, 100, 100, 0.25], [400, 100, 100, 100, 0]] and is_padding(out, 2)
    assert (out.instance_score[:2].tolist(), out.class_index[:2].tolist(), out.track_ids[:2].tolist()) == ([0.6, 0.7], [-1, -1], [3, 5])
    assert node_union_boxes.run(params, [old, new], None, frame(mode="image"))[0]["boxes"].present.tolist() == [True, True, False]
    # `image_overlap_test: false`: on a single image each candidate stays. In the running mode `video` the test runs.
    loose = UnionBoxesParams(keep="first", max_instances=3, image_overlap_test=False)
    assert node_union_boxes.run(loose, [old, new], None, frame(mode="image"))[0]["boxes"].present.tolist() == [True] * 3
    assert same(node_union_boxes.run(loose, [old, new], None, frame())[0]["boxes"], out)
    none = UnionBoxesParams(keep="first", image_overlap_test=True, max_instances=2)
    assert same(node_union_boxes.run(none, [InstanceBoxes.empty(1), None], None, frame())[0]["boxes"], InstanceBoxes.empty(2))
    # No default: a file that does not state the test in the running mode `image` does not load.
    with pytest.raises(ValueError, match="image_overlap_test"):
        UnionBoxesParams(keep="first", max_instances=3)


@pytest.mark.parametrize(("keep", "stay"), [("first", [0, 1, 2]), ("last", [2, 3])])
def test_union_boxes_keep_last_gives_each_candidate_that_no_later_candidate_overlaps_also_inside_the_first_input(keep: str, stay: list[int]) -> None:
    # The candidates 0 and 1 overlap inside the first input, and the candidate 3 of the second input overlaps the candidate 1.
    # `last`: the candidate 1 goes, and the candidate 0 goes for it all the same.
    old = boxes([[100.0, 100, 100, 100, 0], [125, 100, 100, 100, 0], [400, 100, 100, 100, 0]], [0.6, 0.7, 0.8])
    new = boxes([[150.0, 100, 100, 100, 0]], [0.9])
    candidates = np.concatenate([old.boxes, new.boxes])
    for image_overlap_test, mode, rows in ((True, "video", stay), (True, "image", stay), (False, "video", stay), (False, "image", [0, 1, 2, 3])):
        params = UnionBoxesParams(keep=keep, image_overlap_test=image_overlap_test, max_instances=4)
        out = node_union_boxes.run(params, [old, new], None, frame(mode=mode))[0]["boxes"]
        assert out.boxes[out.present].tolist() == candidates[rows].tolist()
    # The row limit comes after the test, in candidate order.
    one = UnionBoxesParams(keep=keep, image_overlap_test=True, max_instances=1)
    assert node_union_boxes.run(one, [old, new], None, frame())[0]["boxes"].boxes.tolist() == candidates[stay[:1]].tolist()


# ---------------------------------------------------------------------------------------------
# unique_keypoints
# ---------------------------------------------------------------------------------------------


def test_v_node_unique_keypoints_1_and_2_need_the_points_of_the_input() -> None:
    params = {"base_points": list(BODY), "distance_ratio": 0.2, "min_points": 3, "iou_threshold": 0.2}
    info = {"keypoints": dataclasses.replace(kp_info(BODY), tracked=True)}
    assert node_unique_keypoints.output_info("n", UniqueKeypointsParams(**params), info)[0] == info
    refuses("V-node.unique_keypoints-1", node_unique_keypoints.output_info, "n", UniqueKeypointsParams(**{**params, "base_points": [*BODY[:2], "body/x"]}), info)
    refuses("V-node.unique_keypoints-2", node_unique_keypoints.output_info, "n", UniqueKeypointsParams(**{**params, "min_points": 4}), info)
    with pytest.raises(ValueError, match="V-node.unique_keypoints-1"):
        UniqueKeypointsParams(**{**params, "base_points": [BODY[0], BODY[1], BODY[0]]})
    with pytest.raises(ValueError, match="V-node.unique_keypoints-1"):
        UniqueKeypointsParams(**{**params, "base_points": [BODY[0]]})
    node_unique_keypoints.output_info("n", UniqueKeypointsParams(**{**params, "base_points": list(BODY[:2])}), info)


@pytest.mark.parametrize(("base", "missing", "stays"), [
    ("ab", True, [True, True, False]),  # the base length 100: the row 62 px away is not near, and the row 5 px away is a duplicate
    ("ad", True, [True, True, False]),  # 300, so the limit is 60
    ("bd", True, [True, False, False]),  # 316.2: the limit is 63.2, and the row 62 px away is a duplicate
    ("abcd", False, [True, False, False]),  # the largest distance is b-d, which are not neighbours in the list
    ("abcd", True, [True, False, False]),  # row 2 has no `c`: its base length is the largest distance of the pairs that it has, b-d
    ("cd", False, [True, True, False]),  # 250, so the limit is 50
    ("cd", True, [True, True, True]),  # row 2 has one base point, so no base length: it is no duplicate, also with 3 points 5 px away
])
def test_unique_keypoints_takes_the_largest_distance_between_two_of_its_base_points_that_are_not_missing(
    base: str, missing: bool, stays: list[bool]
) -> None:
    names = ("body/a", "body/b", "body/c", "body/d")
    first = [[0.0, 0], [100, 0], [0, 50], [0, 300]]
    near = [[x + 5, y] for x, y in first]
    value = kp(names, [first, [[x + 62, y] for x, y in first], near], scores=[0.9, 0.8, 0.7])
    if missing:
        value.xy[2, 2] = np.nan  # `c` is inside the point box, so the box of row 2 does not change
    params = UniqueKeypointsParams(base_points=[f"body/{name}" for name in base], distance_ratio=0.2, min_points=3, iou_threshold=0.2)
    info = {"keypoints": kp_info(names, rows=3)}
    plan = node_unique_keypoints.prepare("n", params, info, info)
    assert node_unique_keypoints.run(params, {"keypoints": value}, None, frame(), plan)[0]["keypoints"].present.tolist() == stays


def test_unique_keypoints_makes_a_duplicate_row_of_a_3d_value_a_padding_row_at_its_index() -> None:
    params = UniqueKeypointsParams(base_points=list(BODY), distance_ratio=0.2, min_points=3, iou_threshold=0.2)
    info = {"keypoints": kp_info(BODY, rows=4, geometry="3d")}
    first = [[0.0, 0], [100, 0], [0, 100]]
    value = kp(BODY, [first, None, [[x + 5, y] for x, y in first], [[x + 500, y] for x, y in first]], scores=[0.6, 0, 0.9, 0.7])
    value = dataclasses.replace(value, z=np.where(value.present[:, None], 2.0, np.full((4, 3), np.nan)), side=np.array([0, -1, 1, 1]))
    value.track_ids[:] = [4, -1, 6, 7]
    plan = node_unique_keypoints.prepare("n", params, info, info)
    out = node_unique_keypoints.run(params, {"keypoints": value}, None, frame(), plan)[0]["keypoints"]
    assert out.present.tolist() == [True, False, False, True] and is_padding(out, 1) and is_padding(out, 2)
    assert (out.side.tolist(), out.track_ids.tolist()) == ([0, -1, -1, 1], [4, -1, -1, 7])
    for row in (0, 3):
        assert same(out.instance(row), value.instance(row))


# ---------------------------------------------------------------------------------------------
# first_of
# ---------------------------------------------------------------------------------------------


def test_v_node_first_of_2_instance_inputs_have_one_instance_source_and_the_same_groups() -> None:
    refuses("V-node.first_of-2", node_first_of.output_info, "n", NoParams(), [boxes_info(), boxes_info(source="hands")])
    refuses("V-node.first_of-2", node_first_of.output_info, "n", NoParams(), [kp_info(BODY), kp_info(HAND)])
    # Two groups are the same only when they have the same mark: one input is crop-only.
    refuses("V-node.first_of-2", node_first_of.output_info, "n", NoParams(), [kp_info(HAND), crop_only(kp_info(HAND))])
    assert node_first_of.output_info("n", NoParams(), [crop_only(kp_info(HAND))] * 2)[0]["value"].groups[0].crop_only
    outputs, _ = node_first_of.output_info("n", NoParams(), [kp_info(BODY), kp_info(BODY)])
    assert outputs["value"] == kp_info(BODY)


def test_first_of_gives_the_first_value_that_is_not_empty_with_its_instance_score() -> None:
    kept = boxes([[1, 2, 3, 4, 0.0], None], [0.6, 0.0])
    values = [boxes([None, None]), kept, boxes([[9, 9, 9, 9, 0.0], None])]
    assert node_first_of.run(NoParams(), values, None, frame(), boxes_info())[0]["value"] is kept
    assert same(node_first_of.run(NoParams(), values[:1], None, frame(), boxes_info())[0]["value"], InstanceBoxes.empty(2))
    assert node_first_of.run(NoParams(), [None, kept], None, frame(), boxes_info())[0]["value"] is kept


def test_v_node_gate_5_and_v_node_flag_when_2_points_name_the_points_of_a_keypoints_port() -> None:
    for points, info, match in ((["body/nope"], kp_info(BODY), "has no point body/nope"), ([BODY[0]], boxes_info(), "points needs a keypoints")):
        gate_params = GateParams(mode="score_above", threshold=0.5, points=points)
        refuses("V-node.gate-5", node_gate.output_info, "n", gate_params, {"value": boxes_info(), "condition": info})
        with pytest.raises(ValueError, match=f"V-node.flag_when-2: n: .*{match}"):
            node_flag_when.output_info("n", FlagWhenParams(mode="score_above", threshold=0.5, points=points), {"value": info})


# ---------------------------------------------------------------------------------------------
# flag_when
# ---------------------------------------------------------------------------------------------


def test_flag_when_gives_true_or_false_from_one_test_on_all_present_rows() -> None:
    assert node_flag_when.output_info("n", FlagWhenParams(mode="is_empty"), {"value": kp_info(BODY)}) == ({"flag": PortInfo("flag")}, [])
    for mode, expect in (("is_empty", [True, False]), ("is_present", [False, True])):
        flags = [node_flag_when.run(FlagWhenParams(mode=mode), {"value": value}, None, frame(), None)[0]["flag"] for value in (kp(BODY, [None, None]), body())]
        assert flags == expect, mode
    scored = boxes([None, [1, 1, 2, 2, 0.0]], [0.0, 0.6])  # one test on all present rows: row 1 is present
    above = [node_flag_when.run(FlagWhenParams(mode="score_above", threshold=t), {"value": scored}, None, frame(), None)[0]["flag"] for t in (0.5, 0.6)]
    assert above == [True, False]  # the test is strict
    assert type(above[0]) is bool
    with pytest.raises(ValueError, match="V-node.flag_when-1"):
        FlagWhenParams(mode="score_above")
    with pytest.raises(ValueError, match="V-node.flag_when-1"):
        FlagWhenParams(mode="is_empty", threshold=0.5)


# ---------------------------------------------------------------------------------------------
# merge
# ---------------------------------------------------------------------------------------------


def test_merge_gives_the_layout_of_format_with_the_groups_of_body_and_of_each_part() -> None:
    """Steps 2 and 4: body keeps its group, the part adds `left_hand` with its input name, `face` has the layout points."""
    infos = {"body": kp_info(BODY, edges=(("body/nose", "body/left_wrist"),)), "left_hand": kp_info(HAND, edges=(("hand/root", "hand/tip"),))}
    outputs, warnings = node_merge.output_info("n", MergeParams(format="wholebody"), infos, None, LAYOUT, {})
    out = outputs["keypoints"]
    assert out.point_names == (*BODY, "left_hand/root", "left_hand/tip", "face/chin")
    assert out.groups == (Group("body", 0, 3, None), Group("left_hand", 3, 2, None), Group("face", 5, 1, "Layout"))
    assert out.edges == (("body/nose", "body/left_wrist"), ("left_hand/root", "left_hand/tip"))
    assert (out.max_instances, out.instance_source, out.geometry) == (2, "person", "2d")
    assert [w["code"] for w in warnings] == ["merge_part_without_landmark_schema"]  # the part has a null landmark_schema


def test_merge_takes_the_rows_of_body_and_a_part_with_no_present_row_leaves_its_group() -> None:
    scenario = scenarios()["merge"]
    first, second = scenario.run()
    assert np.isnan(first.xy[0, 3:]).all() and (first.score[0, 3:] == 0).all()  # no part row: the added group is missing
    assert second.xy[0, 3:5].tolist() == [[95, 105], [90, 125]] and np.isnan(second.xy[0, 5]).all()
    assert second.instance_score.tolist() == [0.8, 0.0] and second.present.tolist() == [True, False]


def test_merge_replaces_a_group_of_body_by_canonical_name_and_keeps_it_on_a_row_with_no_part_row() -> None:
    whole = ("body/nose", "left_hand/left_hand_root", "left_hand/left_thumb1")
    infos = {"body": kp_info(whole), "left_hand": kp_info(HAND)}
    canonical = {"left_hand/left_hand_root": "wrist", "hand/root": "wrist"}
    outputs, warnings = node_merge.output_info("n", MergeParams(format="wholebody"), infos, canonical, LAYOUT, {})
    assert outputs["keypoints"].point_names == (*whole, "face/chin")
    assert ("merge_unfilled_points", {"points": ["left_hand/left_thumb1"]}) in [(w["code"], w["details"]) for w in warnings]
    plan = node_merge.prepare("n", MergeParams(format="wholebody"), infos, outputs, canonical)
    given = kp(whole, [[[1, 1], [2, 2], [3, 3]], [[4, 4], [5, 5], [6, 6]]], [0.7, 0.6])
    part = kp(HAND, [[[9, 9], [8, 8]], None])
    out = node_merge.run(MergeParams(format="wholebody"), {"body": given, "left_hand": part}, None, frame(), plan)[0]["keypoints"]
    assert out.xy[0, :2].tolist() == [[1, 1], [9, 9]] and np.isnan(out.xy[0, 2]).all()  # left_thumb1 is unfilled
    assert out.xy[1, :3].tolist() == [[4, 4], [5, 5], [6, 6]]  # no part row: the points of body stay


def test_merge_map_replaces_an_output_point_with_a_present_part_point() -> None:
    infos = {"body": kp_info(BODY), "left_hand": kp_info(HAND)}
    params = MergeParams(format="wholebody", map={"body/left_wrist": "left_hand/root"})
    outputs, _ = node_merge.output_info("n", params, infos, None, LAYOUT, {})
    plan = node_merge.prepare("n", params, infos, outputs, None)
    out = node_merge.run(params, {"body": body(), "left_hand": kp(HAND, [[[95, 105], [90, 125]], None])}, None, frame(), plan)[0]["keypoints"]
    assert out.xy[0, 0].tolist() == [95, 105] and out.xy[0, 1].tolist() == [200, 100]


def test_v_node_merge_6_7_8_and_9_refuse_a_part_that_does_not_fit() -> None:
    params, hand = MergeParams(format="wholebody"), kp_info(HAND)
    refuses("V-node.merge-6", node_merge.output_info, "n", params, {"body": kp_info(BODY), "face": kp_info(("hand/root", "arm/tip"))}, None, LAYOUT, {})
    refuses("V-node.merge-7", node_merge.output_info, "n", params, {"body": kp_info(BODY), "left_hand": kp_info(HAND, source="hands")}, None, LAYOUT, {})
    refuses("V-node.merge-7", node_merge.output_info, "n", params, {"body": kp_info(BODY), "left_hand": kp_info(HAND, geometry="3d")}, None, LAYOUT, {})
    with pytest.raises(ValueError, match="^V-node.merge-6: n: the group of the part left_hand is crop-only"):
        node_merge.output_info("n", params, {"body": kp_info(BODY), "left_hand": crop_only(hand)}, None, LAYOUT, {})
    faced = dataclasses.replace(hand, groups=(Group("hand", 0, 2, "Test_Hand"),))
    refuses("V-node.merge-8", node_merge.output_info, "n", params, {"body": kp_info(BODY), "face": faced}, None, LAYOUT, {"Test_Hand": ("hand",)})
    _, warnings = node_merge.output_info("n", params, {"body": kp_info(BODY), "left_hand": faced}, None, LAYOUT, {"Test_Hand": ("hand",)})
    assert warnings == []  # a hand schema for left_hand: no warning
    for changes in ({"body/elbow": "left_hand/root"}, {"body/nose": "left_hand/wrist"}, {"body/nose": "face/chin"}):
        refuses("V-node.merge-9", node_merge.output_info, "n", MergeParams(format="wholebody", map=changes), {"body": kp_info(BODY), "left_hand": hand}, None, LAYOUT, {})


def test_the_layouts_are_coco_wholebody_and_mediapipe_holistic() -> None:
    from skellytracker.core.model_spec.landmark_schemas import (
        load_landmark_schema_registry,
    )

    registry = load_landmark_schema_registry()
    whole, holistic = node_merge.layout("wholebody", registry), node_merge.layout("holistic", registry)
    assert [(g.name, g.count, g.landmark_schema) for g in whole.groups] == [
        ("body", 17, "COCO_WholeBody"), ("feet", 6, "COCO_WholeBody"), ("face", 68, "COCO_WholeBody"),
        ("left_hand", 21, "COCO_WholeBody"), ("right_hand", 21, "COCO_WholeBody"),
    ]
    assert [(g.name, g.count, g.landmark_schema) for g in holistic.groups] == [("body", 33, None), ("right_hand", 21, None), ("left_hand", 21, None), ("face", 478, None)]


# ---------------------------------------------------------------------------------------------
# assign_keypoints
# ---------------------------------------------------------------------------------------------

WHOLE = ("body/left_wrist", "body/nose", "left_hand/left_hand_root", "left_hand/left_thumb1")
ASSIGN_INFOS = {"target": kp_info(BODY), "source": kp_info(HAND, source="hands", rows=3)}


def assign_params(**changes: Any) -> AssignKeypointsParams:
    values = {"slots": {"left_hand": "body/left_wrist"}, "source_anchor": "hand/root", "max_distance": 1.0, **changes}
    return AssignKeypointsParams(**values)


def test_v_node_assign_keypoints_2_each_name_is_a_point_of_its_port() -> None:
    for changes in (
        {"slots": {"left_hand": "body/elbow"}},
        {"source_anchor": "hand/wrist"},
        {"map": {"body/elbow": "left_hand/root"}},
        {"map": {"body/nose": "left_hand/wrist"}},
    ):
        refuses("V-node.assign_keypoints-2", node_assign_keypoints.output_info, "n", assign_params(**changes), ASSIGN_INFOS)


def test_v_node_assign_keypoints_3_target_and_source_have_the_same_geometry() -> None:
    infos = {"target": kp_info(BODY), "source": kp_info(HAND, source="hands", geometry="3d")}
    refuses("V-node.assign_keypoints-3", node_assign_keypoints.output_info, "n", assign_params(), infos)


def test_v_node_assign_keypoints_4_source_has_exactly_one_group() -> None:
    infos = {"target": kp_info(BODY), "source": kp_info(("hand/root", "arm/tip"), source="hands")}
    refuses("V-node.assign_keypoints-4", node_assign_keypoints.output_info, "n", assign_params(), infos)


def test_v_node_assign_keypoints_5_a_face_replace_needs_a_map_key_in_the_group_face() -> None:
    infos = {"target": kp_info(("body/nose", "face/chin")), "source": kp_info(("mesh/p1",), source="faces")}
    params = {"slots": {"face": "body/nose"}, "source_anchor": "mesh/p1"}
    refuses("V-node.assign_keypoints-5", node_assign_keypoints.output_info, "n", assign_params(**params), infos)
    refuses("V-node.assign_keypoints-5", node_assign_keypoints.output_info, "n", assign_params(**params, map={"body/nose": "face/p1"}), infos)
    node_assign_keypoints.output_info("n", assign_params(**params, map={"face/chin": "face/p1"}), infos)


def test_v_node_assign_keypoints_6_map_copies_no_point_of_a_crop_only_source_into_a_group_of_landmarks() -> None:
    target = kp_info((*BODY, "body_crop/crop_center"))
    infos = {"target": crop_only(target, "body_crop"), "source": crop_only(kp_info(HAND, source="hands", rows=3))}
    refuses("V-node.assign_keypoints-6", node_assign_keypoints.output_info, "n", assign_params(map={"body/nose": "left_hand/tip"}), infos)
    # A key in a crop-only group of `target` is good, and so is each key when the group of `source` is not crop-only.
    crop_map = assign_params(map={"body_crop/crop_center": "left_hand/tip"})
    outputs, _ = node_assign_keypoints.output_info("n", crop_map, infos)
    node_assign_keypoints.output_info("n", assign_params(map={"body/nose": "left_hand/tip"}), {**infos, "source": ASSIGN_INFOS["source"]})
    # Each group keeps its mark, also the group of the adding slot under the name of the slot.
    assert [(group.name, group.crop_only) for group in outputs["keypoints"].groups] == [("body", False), ("body_crop", True), ("left_hand", True)]


def test_a_replacing_slot_fills_no_landmark_from_a_crop_only_source() -> None:
    """A crop point has no canonical name (V-post.keypoint.canonical_mapping-2), so it fills no point of a replaced group."""
    from pathlib import Path

    from skellytracker.core.model_spec.landmark_schemas import (
        LandmarkGroup,
        LandmarkSchema,
    )
    from skellytracker.core.pipelines.nodes.registry import canonical_point_names

    registry = {
        "Hand2": LandmarkSchema("Hand2", "test", (LandmarkGroup("hand", ("root", "tip")),), {"hand": {"wrist": "root", "end": "tip"}}, Path("Hand2.yaml")),
        # The crop points have the names of the hand points: only the mark keeps them out.
        "HandCrop": LandmarkSchema("HandCrop", "test", (LandmarkGroup("hand_crop", ("root", "tip"), crop_only=True),), {}, Path("HandCrop.yaml")),
    }
    target = PortInfo(
        "keypoints", max_instances=2, instance_source="person", point_names=(*BODY, "left_hand/root", "left_hand/tip"),
        groups=(Group("body", 0, 3, None), Group("left_hand", 3, 2, "Hand2")), geometry="2d",
    )
    source = PortInfo(
        "keypoints", max_instances=3, instance_source="hands", point_names=("crop/root", "crop/tip"),
        groups=(Group("crop", 0, 2, "HandCrop", crop_only=True),), geometry="2d",
    )
    infos, params = {"target": target, "source": source}, assign_params(source_anchor="crop/root")
    canonical = canonical_point_names([target, source], registry)
    assert canonical == {"left_hand/root": "wrist", "left_hand/tip": "end"}  # no point of `source`
    outputs, warnings = node_assign_keypoints.output_info("n", params, infos, canonical)
    assert outputs["keypoints"].groups == target.groups  # the replaced group stays a group of landmarks
    assert [warning["code"] for warning in warnings] == ["merge_unfilled_points"]
    assert node_assign_keypoints.prepare("n", params, infos, outputs, canonical).fills == ()


def test_merge_keeps_the_mark_of_a_group_of_body() -> None:
    info = crop_only(kp_info((*BODY, "left_hand/wrist")), "left_hand")
    outputs, _ = node_merge.output_info("n", MergeParams(format="wholebody"), {"body": info}, None, LAYOUT, {})
    assert [(group.name, group.crop_only) for group in outputs["keypoints"].groups] == [("body", False), ("left_hand", True), ("face", False)]


def test_assign_keypoints_keeps_the_facts_of_target_and_adds_the_group_and_the_edges_of_an_adding_slot() -> None:
    target = kp_info(BODY, edges=(("body/nose", "body/left_wrist"),), depth_unit=None)
    source = PortInfo(
        "keypoints", max_instances=3, instance_source="hands", point_names=HAND, groups=(Group("hand", 0, 2, "Hand21"),),
        geometry="2d", edges=(("hand/root", "hand/tip"),),
    )
    params = assign_params(slots={"right_hand": "body/right_wrist", "left_hand": "body/left_wrist"})
    outputs, warnings = node_assign_keypoints.output_info("n", params, {"target": target, "source": source})
    out = outputs["keypoints"]
    assert warnings == []
    assert out.point_names == (*BODY, "right_hand/root", "right_hand/tip", "left_hand/root", "left_hand/tip")
    assert out.groups == (Group("body", 0, 3, None), Group("right_hand", 3, 2, "Hand21"), Group("left_hand", 5, 2, "Hand21"))
    assert out.edges == (
        ("body/nose", "body/left_wrist"),
        ("right_hand/root", "right_hand/tip"), ("body/right_wrist", "right_hand/root"),
        ("left_hand/root", "left_hand/tip"), ("body/left_wrist", "left_hand/root"),
    )
    assert (out.max_instances, out.instance_source, out.geometry) == (2, "person", "2d")


def test_assign_keypoints_gives_the_warning_merge_unfilled_points_for_a_replaced_group() -> None:
    infos = {"target": kp_info(WHOLE, edges=(("body/nose", "left_hand/left_thumb1"),)), "source": kp_info(HAND, source="hands")}
    outputs, warnings = node_assign_keypoints.output_info("n", assign_params(), infos)
    assert outputs["keypoints"].point_names == WHOLE and outputs["keypoints"].groups == infos["target"].groups
    assert outputs["keypoints"].edges == infos["target"].edges  # a replacing slot adds no edge
    assert [(w["code"], w["node_ids"], w["details"]) for w in warnings] == [
        ("merge_unfilled_points", ("n",), {"points": ["left_hand/left_hand_root", "left_hand/left_thumb1"]})
    ]
    canonical = {"left_hand/left_hand_root": "wrist", "hand/root": "wrist"}
    _, warnings = node_assign_keypoints.output_info("n", assign_params(), infos, canonical)
    assert warnings[0]["details"] == {"points": ["left_hand/left_thumb1"]}
    _, warnings = node_assign_keypoints.output_info("n", assign_params(map={"left_hand/left_thumb1": "left_hand/tip"}), infos, canonical)
    assert warnings == []


def test_assign_keypoints_copies_the_instance_score_of_the_target_row_and_reads_max_distance_at_each_call() -> None:
    scenario = scenarios()["assign_keypoints"]
    _, plan = scenario.plan()
    inputs = scenario.frames[1]
    out = node_assign_keypoints.run(scenario.params, inputs, None, frame(), plan)[0]["keypoints"]
    assert out.instance_score.tolist() == [0.8, 0.0] and out.track_ids.tolist() == [-1, -1]
    assert out.xy[0, 3:].tolist() == [[205, 110], [210, 130], [95, 105], [90, 125]]
    assert out.score[0].tolist() == [0.9] * 7
    near = scenario.params.model_copy(update={"max_distance": 0.01})
    out = node_assign_keypoints.run(near, inputs, None, frame(), plan)[0]["keypoints"]
    assert np.isnan(out.xy[0, 3:]).all() and (out.score[0, 3:] == 0).all() and out.present.tolist() == [True, False]


def with_z(value: InstanceKeypoints, depth: float) -> InstanceKeypoints:
    """The value as a `3d` value: each point of a present row has the depth `depth`."""
    return dataclasses.replace(value, z=np.where(value.present[:, None], np.full(value.score.shape, depth), np.nan))


def test_assign_keypoints_and_merge_keep_z_of_a_3d_value_and_a_missing_point_has_z_nan() -> None:
    scenario = scenarios()["assign_keypoints"]
    scenario.infos = {name: dataclasses.replace(info, geometry="3d", depth_unit="mm") for name, info in scenario.infos.items()}
    _, plan = scenario.plan()
    inputs = {"target": with_z(scenario.frames[1]["target"], 5.0), "source": with_z(scenario.frames[1]["source"], 7.0)}
    out = node_assign_keypoints.run(scenario.params, inputs, None, frame(), plan)[0]["keypoints"]
    assert out.z[0].tolist() == [5.0] * 3 + [7.0] * 4 and is_padding(out, 1)

    scenario = scenarios()["merge"]
    scenario.infos = {name: dataclasses.replace(info, geometry="3d", depth_unit="mm") for name, info in scenario.infos.items()}
    _, plan = scenario.plan()
    inputs = {"body": with_z(scenario.frames[1]["body"], 5.0), "left_hand": with_z(scenario.frames[1]["left_hand"], 7.0)}
    out = node_merge.run(scenario.params, inputs, None, frame(), plan)[0]["keypoints"]
    assert out.geometry == "3d" and out.z[0, :5].tolist() == [5.0] * 3 + [7.0] * 2 and np.isnan(out.z[0, 5:]).all() and is_padding(out, 1)


# ---------------------------------------------------------------------------------------------
# smooth_keypoints, smooth_boxes and redetect_trigger
# ---------------------------------------------------------------------------------------------


def stamped(t: float, mode: str = "video") -> FrameContext:
    return FrameContext(0, t, 640, 480, mode)


@pytest.mark.parametrize("t", [40.0, 30.0])
def test_v_node_smooth_keypoints_3_a_timestamp_that_does_not_increase_is_refused(t: float) -> None:
    params, inputs = SmoothKeypointsParams(), {"keypoints": body()}
    _, state = node_smooth_keypoints.run(params, inputs, None, stamped(40.0))
    before = copy.deepcopy(state)
    refuses("V-node.smooth_keypoints-3", node_smooth_keypoints.run, params, inputs, state, stamped(t))
    assert same(state, before)
    box_state = (((1.0, 2.0, 3.0, 4.0), (0.0,) * 4, 40.0),)
    refuses(
        "V-node.smooth_keypoints-3", node_smooth_boxes.run, SmoothBoxesParams(), {"boxes": boxes([[1, 2, 3, 4, 0.0]])},
        box_state, stamped(t),
    )


def test_smooth_keypoints_gives_the_facts_of_its_input_and_passes_z_and_the_score() -> None:
    info = kp_info(BODY, geometry="3d", depth_unit="mm")
    assert node_smooth_keypoints.output_info("n", SmoothKeypointsParams(), {"keypoints": info}) == ({"keypoints": info}, [])
    first, second = with_z(body(), 1.0), with_z(body(10), 2.0)
    second.score[0], second.raw_score[0] = [0.1, 0.2, 0.3], [1.5, 2.5, 3.5]
    _, state = node_smooth_keypoints.run(SmoothKeypointsParams(), {"keypoints": first}, None, stamped(0.0))
    out = node_smooth_keypoints.run(SmoothKeypointsParams(), {"keypoints": second}, state, stamped(40.0))[0]["keypoints"]
    assert out.z[0].tolist() == [2.0, 2.0, 2.0] and np.isnan(out.z[1]).all() and out.score[0].tolist() == [0.1, 0.2, 0.3]
    assert out.raw_score[0].tolist() == [1.5, 2.5, 3.5] and (out.raw_score[1] == 0).all()  # pipeline.outputs item 9
    assert 100 < out.xy[0, 0, 0] < 110 and out.xy[0, 0, 1] == 100


MOVING = [[[100.0, 100.0], [200.0, 100.0], [150.0, 50.0]], [[103.5, 98.25], [207.0, 101.5], [float("nan"), 50.0]],
          [[111.25, 97.0], [260.0, 140.0], [149.0, 52.5]], [[118.0, 99.5], [215.5, 104.0], [151.5, 51.0]]]
"""Row 0 on four frames, 40 ms apart: a missing point on frame 1, and a jump of the second point on frame 2."""
BEFORE_Z1QA = {
    "one_euro": [
        [[101.15647694864069, 99.58631565640148], [203.23917188757412, 100.33113699706733], [150.0, 50.0]],
        [[107.09827917433623, 98.70169453013989], [203.23917188757412, 100.33113699706733], [149.81251039163536, 50.69935082815293]],
        [[114.52824758328428, 98.8878469934537], [211.27752138988944, 101.72984357434692], [150.13146804110076, 50.77430419258065]],
    ],
    "kalman": [
        [[103.22133757961784, 98.38933121019109], [206.44267515923568, 101.38057324840764], [150.0, 50.0]],
        [[109.10859755467756, 97.33372795938062], [207.24522292993632, 101.55254777070064], [149.05876379773972, 52.35309050565073]],
        [[116.38086408963426, 98.66156898357863], [214.54519788396266, 103.70845892653475], [150.72806133625602, 51.52577974057675]],
    ],
}
"""The output of row 0 on the frames 1 to 3 of `MOVING`, from the node before the three params of skellyspecs ADR-Z1QA."""


def smoothed(params: SmoothKeypointsParams, frames: list[dict[str, Any]], start: Any = None) -> tuple[list[InstanceKeypoints], list[Any]]:
    """Run the node on `frames`, 40 ms apart, from the state `start`. Return the output and the state of each frame."""
    state, outputs, states = start, [], []
    for index, inputs in enumerate(frames):
        result, state = node_smooth_keypoints.run(params, inputs, state, stamped(40.0 * (index + (0 if start is None else 100))))
        outputs.append(result["keypoints"])
        states.append(state)
    return outputs, states


@pytest.mark.parametrize("written", [{}, {"derivative_from": "estimate", "speed_unit": "px"}])
@pytest.mark.parametrize("method", ["one_euro", "kalman"])
def test_smooth_keypoints_with_the_three_defaults_gives_each_bit_of_the_node_before_them(method: str, written: dict[str, Any]) -> None:
    filters = {"one_euro": {"min_cutoff": 0.5, "beta": 0.05, "d_cutoff": 2.0, **written}, "kalman": {}}
    params = SmoothKeypointsParams(filter={"method": method, **filters[method]}, max_gap_ms=50.0, max_velocity=900.0, **({"filter_z": False} if written else {}))
    outputs, _ = smoothed(params, [{"keypoints": kp(BODY, [points, None])} for points in MOVING])
    assert [out.xy[0].tolist() for out in outputs[1:]] == BEFORE_Z1QA[method]


def test_v_node_smooth_keypoints_4_the_input_boxes_and_the_speed_unit_box_need_each_other() -> None:
    box_unit = SmoothKeypointsParams(filter={"method": "one_euro", "speed_unit": "box"})
    refuses("V-node.smooth_keypoints-4", node_smooth_keypoints.output_info, "n", box_unit, {"keypoints": kp_info(BODY)})
    for params in (SmoothKeypointsParams(), SmoothKeypointsParams(filter={"method": "kalman"})):
        refuses("V-node.smooth_keypoints-4", node_smooth_keypoints.output_info, "n", params, {"keypoints": kp_info(BODY), "boxes": boxes_info()})
    infos = {"keypoints": kp_info(BODY), "boxes": boxes_info()}
    assert node_smooth_keypoints.output_info("n", box_unit, infos) == ({"keypoints": kp_info(BODY)}, [])
    for name in ("speed_unit", "derivative_from"):  # the Kalman filter has no derivative
        with pytest.raises(ValueError, match=name):
            SmoothKeypointsParams(filter={"method": "kalman", name: "px"})


@pytest.mark.parametrize("other", [boxes_info(rows=1), boxes_info(source="hands")])
def test_v_node_smooth_keypoints_5_boxes_has_the_source_and_the_rows_of_keypoints(other: PortInfo) -> None:
    params = SmoothKeypointsParams(filter={"method": "one_euro", "speed_unit": "box"})
    refuses("V-node.smooth_keypoints-5", node_smooth_keypoints.output_info, "n", params, {"keypoints": kp_info(BODY), "boxes": other})


def with_units(info: PortInfo, *units: str) -> PortInfo:
    """Return `info` with the depth units `units`."""
    return dataclasses.replace(info, depth_units=frozenset(units))


def test_v_node_smooth_keypoints_6_filter_z_needs_a_3d_input_with_only_the_depth_unit_pixel() -> None:
    params, names = SmoothKeypointsParams(filter_z=True), BODY + HAND
    pixel = with_units(kp_info(names, geometry="3d", depth_unit="pixel"), "pixel")
    assert node_smooth_keypoints.output_info("n", params, {"keypoints": pixel}) == ({"keypoints": pixel}, [])
    for info in (
        with_units(kp_info(names), "pixel"),  # `2d`
        with_units(kp_info(names, geometry="3d", depth_unit="mm"), "mm"),
        # `depth_unit` names only the unit of the first model: the rule reads the unit of each one.
        with_units(kp_info(names, geometry="3d", depth_unit="pixel"), "pixel", "mm"),
        kp_info(names, geometry="3d", depth_unit="pixel"),
    ):
        refuses("V-node.smooth_keypoints-6", node_smooth_keypoints.output_info, "n", params, {"keypoints": info})
        assert node_smooth_keypoints.output_info("n", SmoothKeypointsParams(), {"keypoints": info}) == ({"keypoints": info}, [])


def test_a_node_that_joins_ports_joins_their_depth_units_and_filter_z_refuses_a_part_in_another_unit() -> None:
    """V-node.smooth_keypoints-6: a group that a part in `mm` replaces keeps its name, and holds a z in `mm`."""
    three_d = lambda names, unit, **facts: with_units(kp_info(names, geometry="3d", depth_unit=unit, **facts), unit)
    body_info = three_d(BODY + ("left_hand/root", "left_hand/tip"), "pixel")
    merged, _ = node_merge.output_info("n", MergeParams(format="wholebody"), {"body": body_info, "left_hand": three_d(HAND, "mm")}, None, LAYOUT, {})
    slots = AssignKeypointsParams(slots={"left_hand": "body/left_wrist"}, source_anchor="hand/root", max_distance=1.0)
    assigned, _ = node_assign_keypoints.output_info("n", slots, {"target": body_info, "source": three_d(HAND, "mm", source="hands")})
    # `first_of` takes inputs with the same groups: the unit is not a fact of a group (pipeline.graph, Behaviour item 7).
    first, _ = node_first_of.output_info("n", NoParams(), [body_info, with_units(body_info, "mm")])
    for info in (merged["keypoints"], assigned["keypoints"], first["value"]):
        assert "left_hand" in [group.name for group in info.groups] and info.depth_unit == "pixel" and info.depth_units == {"pixel", "mm"}
        refuses("V-node.smooth_keypoints-6", node_smooth_keypoints.output_info, "n", SmoothKeypointsParams(filter_z=True), {"keypoints": info})


def test_smooth_keypoints_with_the_speed_unit_box_divides_the_speed_by_the_box_size_and_does_not_filter_a_row_with_no_box_size() -> None:
    params = lambda unit: SmoothKeypointsParams(filter={"method": "one_euro", "beta": 0.05, "speed_unit": unit})
    box = lambda size: boxes([None if size is None else [150, 75, size, size, 0.0], None])
    moving = [{"keypoints": body(10.0 * index), "boxes": box(50.0)} for index in range(3)]
    in_px, px_states = smoothed(params("px"), [{"keypoints": frame["keypoints"]} for frame in moving])
    in_box, box_states = smoothed(params("box"), moving)
    # The box size is the mean of the width and the height: 50 px. The speed is 50 times smaller, so the cutoff rises less.
    np.testing.assert_allclose(box_states[1].d, px_states[1].d / 50.0)
    assert 100 < in_box[2].xy[0, 0, 0] < in_px[2].xy[0, 0, 0] < 120
    # No box row, a box below `MIN_BOX_SIZE`, and a present row with a NaN size, which the spec does not name.
    for size in (None, 1e-7, float("nan")):
        step = {"keypoints": body(40.0), "boxes": box(size)}
        (out, again), (state, after) = smoothed(params("box"), [step, {"keypoints": body(50.0), "boxes": box(50.0)}], box_states[2])
        # The output is the input, and the estimate and the derivative stay those of the frame before.
        assert same(out.xy, step["keypoints"].xy) and same(state.est, box_states[2].est) and same(state.d, box_states[2].d)
        assert same(state.input_detected[0], step["keypoints"].xy[0])
        # The next frame with a box size filters from the estimate that stayed.
        assert box_states[2].est[0, 0, 0] < again.xy[0, 0, 0] < 150 and not same(after.est, state.est)


def test_smooth_keypoints_with_derivative_from_input_takes_the_speed_from_the_input_of_the_frame_before() -> None:
    params = lambda source: SmoothKeypointsParams(filter={"method": "one_euro", "beta": 0.05, "derivative_from": source})
    frames = [{"keypoints": body(dx)} for dx in (0.0, 10.0, 20.0)]
    (_, from_est), (_, from_input) = smoothed(params("estimate"), frames), smoothed(params("input"), frames)
    assert same(from_est[1], from_input[1])  # the first estimate is the first input
    # The input moved 10 px in 40 ms. The estimate is behind the input, so the difference to it is larger.
    alpha = 1.0 / (1.0 + 1.0 / (2.0 * math.pi * 0.04))
    assert from_input[2].d[0, 0, 0] == pytest.approx(alpha * 250.0 + (1.0 - alpha) * from_input[1].d[0, 0, 0])
    assert from_est[2].d[0, 0, 0] > from_input[2].d[0, 0, 0]


def test_smooth_keypoints_with_filter_z_filters_z_and_holds_it_for_a_held_point() -> None:
    info = with_units(kp_info(BODY, geometry="3d", depth_unit="pixel"), "pixel")
    frames = [{"keypoints": with_z(body(10.0 * index), 1.0 + 2.0 * index)} for index in range(3)]
    frames[2]["keypoints"].xy[0, 2] = np.nan  # the point `nose` is missing on the last frame
    for filter_z in (False, True):
        params = SmoothKeypointsParams(max_gap_ms=100.0, filter_z=filter_z)
        assert node_smooth_keypoints.output_info("n", params, {"keypoints": info}) == ({"keypoints": info}, [])
        outputs, states = smoothed(params, frames)
        assert outputs[0].z[0].tolist() == [1.0] * 3 and states[2].est.shape == (2, 3, 3 if filter_z else 2)
        if filter_z:
            # z has the filter of x: the same share of the step from the first value to the second.
            share = (outputs[1].xy[0, 0, 0] - 100.0) / 10.0
            assert 0 < share < 1 and outputs[1].z[0].tolist() == pytest.approx([1.0 + 2.0 * share] * 3)
            # A held point has the z of its estimate, as its x and y.
            assert outputs[2].z[0, 2] == outputs[1].z[0, 2] and outputs[2].xy[0, 2].tolist() == outputs[1].xy[0, 2].tolist()
        else:
            # With no `filter_z`, z is that of the input, and a held point has no z.
            assert outputs[1].z[0].tolist() == [3.0] * 3 and np.isnan(outputs[2].z[0, 2]) and not np.isnan(outputs[2].xy[0, 2]).any()
        assert outputs[2].score[0, 2] == 0.9 and is_padding(outputs[2], 1)


def test_smooth_keypoints_with_filter_z_gives_the_z_of_the_input_on_the_first_frame_of_a_row_after_a_reset() -> None:
    """Step 5 and step 11: a held row that resets still holds the old estimate of z."""
    params = SmoothKeypointsParams(max_gap_ms=1000.0, reset_after_ms=40.0, filter_z=True)  # the hold keeps the estimate until the reset
    frames = [{"keypoints": with_z(body(), 1.0)}, {"keypoints": with_z(kp(BODY, [None, None]), 0.0)}, {"keypoints": with_z(body(50.0), 9.0)}]
    outputs, states = smoothed(params, frames)
    assert not states[1].has_state[0]  # the frame with no point resets the row
    assert outputs[2].z[0].tolist() == [9.0] * 3 and same(outputs[2].xy, frames[2]["keypoints"].xy)


def test_smooth_keypoints_with_filter_z_reads_only_x_and_y_for_the_speed_limit() -> None:
    """Step 6.2 with step 6.6: a jump of z, and a z that is NaN, do not refuse a point."""
    params = SmoothKeypointsParams(max_velocity=100.0, filter_z=True)  # 4 px in 40 ms
    jump, no_z = with_z(body(1.0), 500.0), with_z(body(2.0), float("nan"))
    outputs, states = smoothed(params, [{"keypoints": with_z(body(), 1.0)}, {"keypoints": jump}, {"keypoints": no_z}])
    assert (states[1].t_detected[0] == 40.0).all() and (states[2].t_detected[0] == 80.0).all()  # each point is a detection
    assert 1.0 < outputs[1].z[0, 0] < 500.0 and np.isnan(outputs[2].z[0]).all() and not np.isnan(outputs[2].xy[0]).any()


def test_smooth_keypoints_does_not_run_before_its_first_input_and_holds_the_instance_score() -> None:
    params, empty = SmoothKeypointsParams(max_gap_ms=50.0), kp(BODY, [None, None])
    out, state = node_smooth_keypoints.run(params, {"keypoints": empty}, None, stamped(0.0))
    assert state is None and same(out["keypoints"], empty)
    _, state = node_smooth_keypoints.run(params, {"keypoints": body(scores=[0.9, 0.0])}, state, stamped(40.0))
    held, state = node_smooth_keypoints.run(params, {"keypoints": empty}, state, stamped(80.0))
    assert held["keypoints"].present.tolist() == [True, False] and held["keypoints"].instance_score.tolist() == [0.9, 0.0]
    assert held["keypoints"].xy[0].tolist() == [[100, 100], [200, 100], [150, 50]] and is_padding(held["keypoints"], 1)
    gone, _ = node_smooth_keypoints.run(params, {"keypoints": empty}, state, stamped(120.0))
    assert same(gone["keypoints"], empty)


def scored(scores: list[Any], xy: list[Any] | None = None) -> InstanceKeypoints:
    """Two rows of `BODY` with the score of each point. A row of None is a padding row. `xy` gives other positions."""
    out = kp(BODY, [None if row is None else [[100, 100], [200, 100], [150, 50]] for row in scores])
    for i, row in enumerate(scores):
        if row is not None:
            out.score[i] = row
            if xy is not None:
                out.xy[i] = xy[i]
    return out


def test_smooth_keypoint_scores_keeps_a_float64_state_for_each_row_and_point_and_blends_only_a_point_with_a_measurement() -> None:
    params, nan = SmoothKeypointScoresParams(period_frames=1), float("nan")
    out, state = node_smooth_keypoint_scores.run(params, {"keypoints": scored([[1.0, 0.5, 0.25], [0.0, 1.0, 0.5]])}, None, frame(0))
    assert out["keypoints"].score.tolist() == [[1.0, 0.5, 0.25], [0.0, 1.0, 0.5]]  # each first score passes
    assert state.dtype == np.float64 and state.tolist() == [[1.0, 0.5, 0.25], [0.0, 1.0, 0.5]]
    # Row 1 is not present, and point 1 of row 0 has no y: their state stays, and the score of the input passes.
    second = scored([[0.0, 0.0, 0.75], None], [[[7, 8], [9, nan], [1, 2]], None])
    out, after = node_smooth_keypoint_scores.run(params, {"keypoints": second}, state, frame(1))
    assert out["keypoints"].score.tolist() == [[0.5, 0.0, 0.5], [0.0, 0.0, 0.0]] and is_padding(out["keypoints"], 1)
    assert after.tolist() == [[0.5, 0.5, 0.5], [0.0, 1.0, 0.5]] and state.tolist() == [[1.0, 0.5, 0.25], [0.0, 1.0, 0.5]]
    out, _ = node_smooth_keypoint_scores.run(params, {"keypoints": scored([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])}, after, frame(2))
    assert out["keypoints"].score.tolist() == [[0.25, 0.25, 0.25], [0.5, 0.5, 0.25]]  # the score 0 of a measurement is blended
    # The row decides, not its positions: a row that is not present keeps its state, also when it has positions (step 7).
    stale = scored([[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]])
    stale.present[1] = False
    assert node_smooth_keypoint_scores.run(params, {"keypoints": stale}, after, frame(2))[1][1].tolist() == after[1].tolist()
    # A point with no measurement on its first frame keeps an empty state, so its first score passes later.
    _, state = node_smooth_keypoint_scores.run(params, {"keypoints": scored([[0.0, 1.0, 1.0], None], [[[nan, nan], [9, 9], [1, 2]], None])}, None, frame(0))
    assert np.isnan(state[0, 0]) and np.isnan(state[1]).all() and state[0, 1:].tolist() == [1.0, 1.0]
    out, _ = node_smooth_keypoint_scores.run(params, {"keypoints": scored([[0.6, 0.0, 0.0], [0.3, 0.2, 0.1]])}, state, frame(1))
    assert out["keypoints"].score.tolist() == [[0.6, 0.5, 0.5], [0.3, 0.2, 0.1]]


def test_smooth_keypoint_scores_changes_only_the_score_and_takes_a_new_period_with_the_state_of_before() -> None:
    info = kp_info(BODY, geometry="3d", depth_unit="mm", tracked=True, sided=True)
    assert node_smooth_keypoint_scores.output_info("n", SmoothKeypointScoresParams(period_frames=9), {"keypoints": info}) == ({"keypoints": info}, [])
    assert node_smooth_keypoint_scores.READS_EMPTY == frozenset()  # an empty input stops the node, so its state stays (step 2)
    first, second = with_z(body(), 1.0), with_z(body(10), 2.0)
    first.score[0], second.score[0], second.raw_score[0] = 1.0, 0.0, [1.5, 2.5, 3.5]
    second.track_ids[0], second.side[0] = 7, 1
    _, state = node_smooth_keypoint_scores.run(SmoothKeypointScoresParams(period_frames=9), {"keypoints": first}, None, frame(0))
    out = node_smooth_keypoint_scores.run(SmoothKeypointScoresParams(period_frames=9), {"keypoints": second}, state, frame(1))[0]["keypoints"]
    np.testing.assert_allclose(out.score, [[0.9, 0.9, 0.9], [0.0, 0.0, 0.0]], rtol=0, atol=1e-12)
    assert same(dataclasses.replace(out, score=second.score), second)
    # `set_params` gives the node other params and the same state (step 9).
    out = node_smooth_keypoint_scores.run(SmoothKeypointScoresParams(period_frames=1), {"keypoints": second}, state, frame(1))[0]["keypoints"]
    assert out.score[0].tolist() == [0.5, 0.5, 0.5]
    for period in (0, 2.5, None):
        with pytest.raises(ValueError, match="period_frames"):
            SmoothKeypointScoresParams(period_frames=period)
    with pytest.raises(ValueError, match="period_frames"):
        SmoothKeypointScoresParams()


def test_smooth_boxes_passes_the_instance_score_and_clears_its_state_on_an_empty_input() -> None:
    box, empty = boxes([[100, 100, 50, 80, 0.0], None], [0.6, 0.0]), boxes([None, None])
    out, state = node_smooth_boxes.run(SmoothBoxesParams(), {"boxes": box}, None, stamped(0.0))
    assert out["boxes"].instance_score.tolist() == [0.6, 0.0] and state is not None
    out, after = node_smooth_boxes.run(SmoothBoxesParams(), {"boxes": empty}, state, stamped(40.0))
    assert same(out["boxes"], empty) and after is None
    assert node_smooth_boxes.output_info("n", SmoothBoxesParams(), {"boxes": boxes_info()}) == ({"boxes": boxes_info()}, [])


def test_smooth_boxes_and_hold_boxes_copy_the_class_index_and_boxes_from_points_gives_none() -> None:
    box = boxes([[100, 100, 50, 80, 0.0], None])
    box.class_index[0] = 2
    smoothed = node_smooth_boxes.run(SmoothBoxesParams(), {"boxes": box}, None, stamped(0.0))[0]["boxes"]
    held = node_hold_boxes.run(HoldBoxesParams(), {"previous": boxes([None, None]), "current": box}, None, frame())[0]["boxes"]
    assert smoothed.class_index.tolist() == held.class_index.tolist() == [2, -1]
    made = box_of(BoxesFromPointsParams(), {"keypoints": body()})
    assert made.present[0] and made.class_index[0] == -1  # a keypoints row has no class


def test_v_node_redetect_trigger_2_box_missing_needs_the_input_previous_boxes() -> None:
    params = RedetectTriggerParams(max_frames_without_redetect=1, fitness_checks=[{"check": "box_missing"}])
    refuses("V-node.redetect_trigger-2", node_redetect_trigger.output_info, "n", params, {})
    outputs, warnings = node_redetect_trigger.output_info("n", params, {"previous_boxes": boxes_info(rows=1)})
    assert (outputs, warnings) == ({"redetect": PortInfo("flag")}, [])


def test_redetect_trigger_gives_true_or_false_and_reads_the_maximum_at_each_call() -> None:
    inputs: dict[str, Any] = {}  # no required input: the node runs on each frame
    out, last = node_redetect_trigger.run(RedetectTriggerParams(max_frames_without_redetect=3), inputs, None, frame(0))
    assert out["redetect"] is True and last == 0
    out, last = node_redetect_trigger.run(RedetectTriggerParams(max_frames_without_redetect=3), inputs, last, frame(2))
    assert out["redetect"] is False and last == 0
    out, last = node_redetect_trigger.run(RedetectTriggerParams(max_frames_without_redetect=2), inputs, last, frame(2))
    assert out["redetect"] is True and last == 2
    out, last = node_redetect_trigger.run(RedetectTriggerParams(max_frames_without_redetect=9), inputs, last, frame(3, mode="image"))
    assert out["redetect"] is True and last is None
