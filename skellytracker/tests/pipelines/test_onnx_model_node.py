"""The node type `onnx_model` in a run, on ONNX models that `onnx.helper` makes, on the CPU EP."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pytest

from skellytracker.core.detectors.generic import create_onnx_detector
from skellytracker.core.pipelines import (
    Frame,
    check_pipeline,
    load_pipeline,
    start_pipeline,
)
from skellytracker.core.pipelines._runtime.onnx_model import (
    OnnxModelRunner,
)
from skellytracker.core.pipelines._runtime.resolve import resolve
from skellytracker.core.pipelines.config import PipelineConfig
from skellytracker.core.pipelines.values import InstanceBoxes
from skellytracker.core.tracker.tracker_presets import pipeline_point_metadata
from skellytracker.tests.detectors.onnx_models import (
    coordinate_model,
    keypoint_model,
    tiny_model,
)
from skellytracker.tests.detectors.test_generic_detectors import (
    PACKED_ROWS,
    POSE_ROWS,
    none_sidecar,
    pose_sidecar,
)
from skellytracker.tests.model_spec.sidecars import (
    BASES,
    _size,
    with_crop_outputs,
    write_yaml,
)
from skellytracker.tests.pipelines.pipeline_models import (
    KEYPOINT_KEY,
    KEYPOINT_RAW_SCORES,
    KEYPOINT_SCORES,
    OBJECT_KEY,
    detector_pipeline,
    image,
    isolate,
    keypoint_sidecar,
    port_values,
    pose_pipeline,
    write_models,
    write_sidecar,
)


@pytest.fixture(autouse=True)
def private_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    isolate(monkeypatch, tmp_path)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return write_models(tmp_path / "user", graphs=True)


def one_frame(root: Path, value: int = 1, **person_params) -> dict:
    """Run one frame of `detector_pipeline`. Return the port values: `person.boxes` and `body.keypoints`."""
    config = load_pipeline(detector_pipeline(**person_params), user_root=root)
    with start_pipeline(config, camera_ids=[0], running_mode="image", user_root=root) as run:
        run.process(Frame(image(value), 0))
        return port_values(run)


def test_an_object_detector_gives_the_present_rows_first_in_score_order_with_class_index_and_padding_rows_last(root: Path) -> None:
    result = one_frame(root, max_instances=3)
    boxes = result["person.boxes"]
    assert boxes.present.tolist() == [True, True, False]
    # Each box is `(cx, cy, w, h, rotation)` with the rotation 0, and the instance score is the detection score of the row.
    np.testing.assert_allclose(boxes.boxes[:2], [[6, 6, 8, 8, 0], [25, 25, 10, 10, 0]])
    np.testing.assert_allclose(boxes.instance_score, [0.9, 0.75, 0.0], rtol=1e-6)
    assert boxes.class_index.tolist() == [0, 0, -1] and boxes.track_ids.tolist() == [-1, -1, -1]
    assert np.isnan(boxes.boxes[2]).all()  # the padding values of pipeline.outputs


def test_max_instances_keeps_the_rows_with_the_highest_scores(root: Path) -> None:
    boxes = one_frame(root, max_instances=1)["person.boxes"]
    assert boxes.boxes.shape == (1, 5) and boxes.present.tolist() == [True]
    np.testing.assert_allclose(boxes.instance_score, [0.9], rtol=1e-6)


def test_a_selection_none_detector_gives_the_rows_with_the_highest_scores_in_score_order(root: Path) -> None:
    write_sidecar(root, none_sidecar(), tiny_model([3, 3, 32, 32], {"output0": PACKED_ROWS}))
    boxes = one_frame(root, max_instances=2)["person.boxes"]  # the decode keeps the row order: the scores 0.5, 0.9 and 0.75
    np.testing.assert_allclose(boxes.instance_score, [0.9, 0.75], rtol=1e-6)
    assert boxes.class_index.tolist() == [1, 0] and boxes.present.all()


def test_a_model_with_both_roles_gives_boxes_and_keypoints_with_the_same_rows_in_score_order(root: Path) -> None:
    write_sidecar(root, pose_sidecar(), tiny_model([3, 3, 32, 32], {"output0": POSE_ROWS}))

    def one_pose_frame(**pose_params) -> tuple:
        config = load_pipeline(pose_pipeline(**pose_params), user_root=root)
        with start_pipeline(config, camera_ids=[0], running_mode="image", user_root=root) as run:
            run.process(Frame(image(1, 64, 64), 0))
            values = port_values(run)
        return values["body.boxes"], values["body.keypoints"]

    # The decode keeps the rows 0, 1 and 3 with the scores 0.5, 0.9 and 0.75. The node gives them by score, then a padding row.
    boxes, points = one_pose_frame(max_instances=4)
    assert boxes.present.tolist() == points.present.tolist() == [True, True, True, False]
    np.testing.assert_allclose(boxes.instance_score, [0.9, 0.75, 0.5, 0.0], rtol=1e-6)
    np.testing.assert_array_equal(points.instance_score, boxes.instance_score)  # the detection score of the row
    assert boxes.class_index.tolist() == [1, 0, 0, -1]
    np.testing.assert_allclose(boxes.boxes[:3, :2], [[14, 14], [52, 52], [12, 12]])
    assert points.point_names == ("body/a", "body/b", "body/c")
    # Row i of `keypoints` is the keypoint row of box row i, in source pixels. Point `c` of the last present row is missing.
    np.testing.assert_allclose(points.xy[:3], [[[10, 10], [18, 18], [14, 14]], [[60, 52], [80, 60], [-4, 70]], [[8, 8], [16, 16], [np.nan] * 2]])
    np.testing.assert_allclose(points.score[:3], [[0.7, 0.6, 0.5], [0.9, 0.4, 0.3], [0.9, 0.8, 0]], rtol=1e-6)
    np.testing.assert_array_equal(points.raw_score, points.score)
    assert np.isnan(points.xy[3]).all() and (points.score[3] == 0).all() and points.z is None
    # `max_instances` keeps the rows with the highest scores, and `object_decode` drops a keypoint row with its detection row.
    boxes, points = one_pose_frame(max_instances=1)
    np.testing.assert_allclose(points.xy, [[[10, 10], [18, 18], [14, 14]]])
    boxes, points = one_pose_frame(max_instances=2, object_decode={"keep_classes": ["person"], "min_score": 0.6})
    assert boxes.present.tolist() == points.present.tolist() == [True, False] and boxes.class_index.tolist() == [0, -1]
    np.testing.assert_allclose(points.xy[0, 0], [60, 52])
    # `keypoint_decode` sets `clamp_keypoints` of the sidecar for this node: the points go to the 64 x 64 image.
    _, points = one_pose_frame(max_instances=4, keypoint_decode={"clamp_keypoints": True})
    np.testing.assert_allclose(points.xy[1], [[60, 52], [64, 60], [0, 64]])
    np.testing.assert_allclose(points.score[1], [0.9, 0.4, 0.3], rtol=1e-6)


def test_a_heatmap_model_with_one_subject_takes_the_full_image_and_gives_the_output_keypoints(root: Path) -> None:
    """A DeepLabCut model: no box, one present row, and the point names of the model."""
    heatmap, locref = np.full((1, 3, 5, 5), -9, np.float32), np.zeros((1, 6, 5, 5), np.float32)
    heatmap[0, 0, 1, 2], heatmap[0, 1, 4, 4], heatmap[0, 2, 0, 0] = 3, 2, -1  # (row, column) of the points a, b and c
    locref[0, 0, 1, 2] = 0.5
    sidecar = BASES["heatmap"]()
    sidecar["license"]["model"] = {"id": "unknown", "unknown_reason": "The user gave none."}  # a model of the user root
    write_sidecar(root, sidecar, tiny_model([3, 3, 32, 32], {"heatmap": heatmap, "locref": locref}))
    pipeline = pose_pipeline(size="m")
    pipeline["outputs"] = {"keypoints": "body.keypoints"}
    config = load_pipeline(pipeline, user_root=root)
    schema = check_pipeline(config, user_root=root).output_schema["keypoints"]
    assert schema["max_instances"] == 1 and schema["point_names"] == ["body/a", "body/b", "body/c"]
    with start_pipeline(config, camera_ids=[0, 1], running_mode="video", user_root=root) as run:
        found = run.process_batch({camera: Frame(image(1, 64, 64), 0, 0) for camera in (0, 1)})
    for camera in (0, 1):
        points = found[camera]["keypoints"]
        assert points.present.tolist() == [True] and points.instance_score.tolist() == [1.0]
        # The 64 x 64 image is two times the model input: (2.5 * 8 + 0.5 * 7.2801) * 2 = 47.2801.
        np.testing.assert_allclose(points.xy, [[[47.2801, 24], [72, 72], [8, 8]]], rtol=1e-6)
        np.testing.assert_allclose(points.score, [[1 / (1 + np.exp(-value)) for value in (3, 2, -1)]], rtol=1e-6)
    metadata = pipeline_point_metadata(pipeline, user_root=root)
    assert metadata.keypoint_names == ("a", "b", "c") and metadata.connections == (("a", "b"), ("b", "c"))
    with pytest.raises(ValueError, match="^V-node.onnx_model-5: body: max_instances 2 .*limit 1"):
        load_pipeline({**pipeline, "nodes": pose_pipeline(size="m", max_instances=2)["nodes"]}, user_root=root)


def test_a_top_down_model_gives_row_i_from_box_row_i_with_the_instance_score_of_the_box_and_no_score_threshold(root: Path) -> None:
    result = one_frame(root, max_instances=3)
    body = result["body.keypoints"]
    assert body.point_names == ("body/a", "body/b", "body/c")  # the names of the port facts: `<group>/<point>`
    assert body.present.tolist() == [True, True, False] and body.track_ids.tolist() == [-1, -1, -1]
    np.testing.assert_array_equal(body.instance_score, result["person.boxes"].instance_score)
    # Point `a` is the centre of each crop. Point `c` is missing: NaN and the score 0. The node sets no low score to NaN.
    np.testing.assert_allclose(body.xy[:2, 0], [[6, 6], [25, 25]])
    np.testing.assert_allclose(body.score, [KEYPOINT_SCORES, KEYPOINT_SCORES, [0, 0, 0]], rtol=1e-6)  # the mapped scores
    # raw_score: the decode scores before the map. The missing point `c` and the padding row have 0 (pipeline.outputs item 9).
    assert body.raw_score.shape == (3, 3) and body.raw_score.dtype == np.float64
    np.testing.assert_allclose(body.raw_score, [KEYPOINT_RAW_SCORES, KEYPOINT_RAW_SCORES, [0, 0, 0]], rtol=1e-6)
    assert np.isnan(body.xy[:2, 2]).all() and np.isnan(body.xy[2]).all()
    assert body.z is None and body.geometry == "2d"  # a `2d` model gives no z


def test_a_top_down_model_with_a_crop_score_and_a_class_gives_a_padding_row_the_side_and_the_depth(root: Path) -> None:
    """The form of a hand landmark model: the crop score is the mean of the crop, and the class value is 0.6 times it."""
    write_sidecar(root, BASES["coordinate"](), coordinate_model())
    data = detector_pipeline(max_instances=2)
    data["nodes"][1]["params"]["side_from_class"] = {"left": "left", "right": "right"}
    data["outputs"] = {"hands": "body.keypoints"}
    config = load_pipeline(data, user_root=root)
    with start_pipeline(config, camera_ids=[0], running_mode="image", user_root=root) as run:
        schema = run.output_schema["hands"]
        assert (schema["sided"], schema["geometry"], schema["depth_unit"]) == (True, "3d", "pixel")
        frames = {}
        for value in (255, 204, 51):
            result = run.process(Frame(image(value), 0))
            frames[value] = port_values(run)["body.keypoints"]
            assert result["node_ran"] == {"person": True, "body": True}  # the model ran, also when no instance is present
            assert result["hands"].side.tolist() == frames[value].side.tolist()
    # The two crops go over the edge of the image, so their mean is a little below the value of the image / 255.
    bright, dim, dark = frames[255], frames[204], frames[51]
    assert bright.present.tolist() == dim.present.tolist() == [True, True]
    assert (bright.side.tolist(), dim.side.tolist()) == ([1, 1], [0, 0])  # the class `high` is `right`, and `low` is `left`
    np.testing.assert_allclose(bright.xy[:, 0], [[6, 6], [25, 25]])
    # The model gives z as 0.25 and -0.5 of its input width. In source pixels that is the same part of the crop width: 10 and 12.5.
    np.testing.assert_allclose(bright.z, [[2.5, -5, np.nan], [3.125, -6.25, np.nan]])
    assert bright.score.tolist() == [[1, 1, 0]] * 2
    # An instance that is not present by its crop score: a padding row at its index, with no side. Its box row stays.
    assert dark.present.tolist() == [False, False] and dark.side.tolist() == [-1, -1]
    assert np.isnan(dark.xy).all() and np.isnan(dark.z).all() and not dark.score.any() and not dark.instance_score.any()
    # `keypoint_decode` changes the threshold of the sidecar for one node.
    data["nodes"][1]["params"]["keypoint_decode"] = {"min_crop_score": 0.1}
    with start_pipeline(load_pipeline(data, user_root=root), camera_ids=[0], running_mode="image", user_root=root) as run:
        run.process(Frame(image(51), 0))
        low = port_values(run)["body.keypoints"]
    assert low.present.tolist() == [True, True] and low.side.tolist() == [0, 0]


@pytest.mark.parametrize(("crop_score", "class_value", "keypoint_decode", "present", "side"), [
    (0.9, 0.6, {}, True, 1),  # the class `high` is `right`
    (0.9, 0.4, {}, True, 0),
    (0.9, np.nan, {}, True, -1),  # a NaN class value gives no class
    (0.5, 0.6, {}, False, -1),  # equal to `min_crop_score` is not present
    (0.5, 0.6, {"min_crop_score": 0.25}, True, 1),
    (np.nan, 0.6, {"min_crop_score": 0.0}, False, -1),
])
def test_a_simcc_model_with_a_crop_score_and_a_class_gives_a_padding_row_and_the_side_and_keeps_its_decode_scores(
    root: Path, crop_score: float, class_value: float, keypoint_decode: dict, present: bool, side: int,
) -> None:
    plain = one_frame(root, max_instances=2)["body.keypoints"]  # the same SimCC outputs, with no crop score and no class
    more = {"presence": np.full((1, 1), crop_score, np.float32), "side": np.full((1, 1), class_value, np.float32)}
    write_sidecar(root, with_crop_outputs(keypoint_sidecar(), "m"), keypoint_model(more))
    data = detector_pipeline(max_instances=2)
    data["nodes"][1]["params"].update(side_from_class={"left": "left", "right": "right"}, keypoint_decode=keypoint_decode)
    data["outputs"] = {"hands": "body.keypoints"}
    with start_pipeline(load_pipeline(data, user_root=root), camera_ids=[0], running_mode="image", user_root=root) as run:
        assert run.output_schema["hands"]["sided"]
        result = run.process(Frame(image(1), 0))
        found = port_values(run)["body.keypoints"]
    assert plain.present.tolist() == [True, True] and result["node_ran"] == {"person": True, "body": True}
    assert found.present.tolist() == [present] * 2 and found.side.tolist() == result["hands"].side.tolist() == [side] * 2
    if present:
        for name in ("xy", "score", "raw_score", "instance_score"):
            np.testing.assert_array_equal(getattr(found, name), getattr(plain, name))
        assert found.raw_score[0].tolist() == KEYPOINT_RAW_SCORES
    else:
        assert np.isnan(found.xy).all() and not found.score.any() and not found.raw_score.any() and not found.instance_score.any()


@pytest.mark.parametrize("loop", [True, False])
def test_the_two_hand_pipeline_forms_of_adr_w7yw_load_and_run_on_a_palm_model_and_a_hand_model(root: Path, loop: bool) -> None:
    """The graph of skellyspecs ADR-W7YW on generated models: a detector with both roles, and a top-down model with a crop score and a class."""
    write_sidecar(root, BASES["coordinate"](), coordinate_model())
    palm, content = pose_sidecar(), tiny_model([3, 3, 32, 32], {"output0": POSE_ROWS})
    palm["model_id"], palm["sizes"] = "demo-palm3", {"n": _size("demo-palm3", "n", 32, 32, [[3, 4, 15]])}
    folder = root / "detectors" / "keypoint_detectors" / "demo" / "palm3"
    folder.mkdir(parents=True)
    for artifact in palm["sizes"]["n"]["onnx"]["precision_artifacts"].values():
        artifact["sha256"] = hashlib.sha256(content).hexdigest()
        (folder / artifact["filename"]).write_bytes(content)
    write_yaml(folder / "demo-palm3.yaml", palm)
    rows = 3 if loop else 4
    palm_node = {"id": "palm", "type": "onnx_model", "inputs": {"image": "frame.image"},
                 "params": {"key": "demo-palm3@demo-exporter==0.1.0", "size": "n", "max_instances": rows - 1 if loop else rows, "execution_provider": "cpu"}}
    nodes = [
        palm_node,
        {"id": "palm_roi", "type": "boxes_from_points", "inputs": {"keypoints": "palm.keypoints", "boxes": "palm.boxes"},
         "params": {"size_rule": "box", "alignment_start": "palm/a", "alignment_end": "palm/b", "target_rotation_deg": 90, "shift_y": -0.5,
                    "square_long": True, "expand_ratio": 2.6}},
        {"id": "roi", "type": "union_boxes", "inputs": ["palm_roi.boxes"], "params": {"keep": "first", "iou_threshold": 0.5, "image_overlap_test": True, "max_instances": rows}},
        {"id": "hands", "type": "onnx_model", "inputs": {"image": "frame.image", "boxes": "roi.boxes"},
         "params": {"key": KEYPOINT_KEY, "size": "m", "side_from_class": {"left": "left", "right": "right"}, "execution_provider": "cpu"}},
        {"id": "tracked", "type": "associate", "inputs": {"keypoints": "hands.keypoints"}},
    ]
    if loop:
        palm_node["inputs"]["run_if"] = "need_palm.flag"
        nodes[2]["inputs"].insert(0, "next_roi.boxes")
        nodes[:0] = [
            {"id": "next_roi", "type": "boxes_from_points", "inputs": {"keypoints": "hands.keypoints@prev"},
             "params": {"points": ["hands/a", "hands/b"], "derived_points": {"mcp": {"hands/a": 0.5, "hands/b": 0.5}}, "size_rule": "bounds",
                        "alignment_start": "hands/a", "alignment_end": "mcp", "target_rotation_deg": 90, "shift_y": -0.1, "square_long": True,
                        "expand_ratio": 2.1}},
            {"id": "need_palm", "type": "flag_when", "inputs": {"value": "next_roi.boxes"}, "params": {"mode": "count_below", "count": 2}},
        ]
    data = {**detector_pipeline(), "nodes": nodes, "outputs": {"hands": "tracked.keypoints"}}
    with start_pipeline(load_pipeline(data, user_root=root), camera_ids=[0], running_mode="video", fps=30.0, user_root=root) as run:
        schema = run.output_schema["hands"]
        assert (schema["sided"], schema["geometry"], schema["tracked"], schema["max_instances"], schema["instance_source"]) == (True, "3d", True, rows, "roi")
        present = []
        for index, value in enumerate((255, 255, 51, 255)):
            result = run.process(Frame(image(value, 64, 64), index, timestamp_ms=index * 1000 / 30))
            hands, ports = result["hands"], port_values(run)
            assert result["node_ran"] == {"palm": True, "hands": True}  # fewer than 2 hands in each frame, so the palm model runs
            # A hand that is not present by its crop score is a padding row at the index of its ROI: no side, no track and no point.
            assert not (hands.present & ~ports["roi.boxes"].present).any()
            assert ((hands.side >= 0) == hands.present).all() and ((hands.track_ids >= 0) == hands.present).all()
            assert np.isfinite(hands.z[hands.present][:, :2]).all() and np.isnan(hands.xy[~hands.present]).all()
            present.append(int(hands.present.sum()))
        # The dark frame has no crop score above the threshold. With one input, `union_boxes` tests no candidate: the two palm rows stay.
        assert present == ([1, 1, 0, 1] if loop else [2, 2, 0, 2])


def test_a_boxes_value_with_a_padding_row_before_a_present_row_keeps_its_rows_and_a_padded_crop_gives_no_row(root: Path) -> None:
    resolved = resolve(PipelineConfig.model_validate(detector_pipeline(max_instances=2)), root)
    detector = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)  # a batch-3 session: one crop, two padded items
    runner = OnnxModelRunner(resolved.nodes["body"], "fp32", [detector.session])
    boxes = InstanceBoxes.empty(2)
    boxes.boxes[1], boxes.instance_score[1], boxes.present[1] = (25, 25, 10, 10, 0), 0.4, True
    spans: list[str] = []
    (outputs,) = runner.run(0, [image(1)], [boxes], lambda span, start, end: spans.append(span))
    value = outputs["keypoints"]
    assert value.present.tolist() == [False, True] and value.instance_score.tolist() == [0.0, 0.4]
    np.testing.assert_allclose(value.xy[1, 0], [25, 25])
    assert np.isnan(value.xy[0]).all() and spans == ["preprocess", "inference", "postprocess"]


@pytest.mark.parametrize("bad", [(6, 6, 0, 0, 0), (float("nan"), 6, 8, 8, 0), (6, 6, 8, float("inf"), 0)])
def test_a_present_box_with_no_valid_crop_gives_a_padding_row_and_the_other_rows_run(root: Path, bad: tuple[float, ...]) -> None:
    """skellyspecs ADR-2P5T: such a box is a miss and not an error."""
    resolved = resolve(PipelineConfig.model_validate(detector_pipeline(max_instances=2)), root)
    detector = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)
    runner = OnnxModelRunner(resolved.nodes["body"], "fp32", [detector.session])
    boxes = InstanceBoxes.empty(2)
    boxes.boxes[:], boxes.instance_score[:], boxes.present[:] = [bad, (25, 25, 10, 10, 0)], [0.9, 0.4], True
    value = runner.run(0, [image(1)], [boxes])[0]["keypoints"]
    assert value.present.tolist() == [False, True] and value.instance_score.tolist() == [0.0, 0.4]
    assert np.isnan(value.xy[0]).all() and (value.score[0] == 0).all()
    np.testing.assert_allclose(value.xy[1, 0], [25, 25])
    boxes.present[1] = False  # no box with a valid crop is left
    assert not runner.run(0, [image(1)], [boxes])[0]["keypoints"].present.any()


def test_the_timer_of_a_generic_detector_gets_three_spans_in_order_and_changes_no_result(root: Path) -> None:
    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)
    spans: list[tuple[str, int, int]] = []
    (timed,), (plain,) = detector.detect([image(1)], timer=lambda *span: spans.append(span)), detector.detect([image(1)])
    np.testing.assert_array_equal(timed.boxes, plain.boxes)
    assert [span[0] for span in spans] == ["preprocess", "inference", "postprocess"]
    assert all(start <= end for _, start, end in spans) and spans[0][2] == spans[1][1] and spans[1][2] == spans[2][1]
    assert detector.detect([], timer=lambda *span: pytest.fail("no model run, no span")) == []
