"""The generic detectors, on tiny ONNX models that `onnx.helper` makes, with sidecars in a temporary root."""
from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import onnx
import pytest

from skellytracker.core.detectors.factory import create_onnx_detector
from skellytracker.core.detectors.keypoint_detectors.onnx_keypoint_detector import (
    OnnxKeypointDetector,
)
from skellytracker.core.detectors.models import artifact_download as download
from skellytracker.core.detectors.models import catalog
from skellytracker.core.detectors.models.catalog import (
    DetectorUnavailableError,
    get_detector,
    load_detector_sidecar,
)
from skellytracker.core.detectors.models.inference import session_batch
from skellytracker.core.detectors.models.session import open_session
from skellytracker.core.detectors.object_detectors.onnx_object_detector import (
    OnnxObjectDetector,
    decode_objects,
)
from skellytracker.core.detectors.processing.pre.preprocess import resize_geometry
from skellytracker.core.errors import VRAMExhaustionError
from skellytracker.core.model_spec import artifacts
from skellytracker.core.model_spec.model import (
    BatchingSpec,
    NmsSpec,
    ResizeSpec,
    SidecarSpec,
)
from skellytracker.core.model_spec.skeleton_lines import overlay_edges, overlay_groups
from skellytracker.tests.detectors.onnx_models import (
    BOXES,
    coordinate_model,
    keypoint_model,
    object_model,
    tiny_model,
)
from skellytracker.tests.detectors.test_generic_download import (
    fake_fetch,
    zipped,
)
from skellytracker.tests.model_spec.sidecars import (
    BASES,
    MISSING,
    SCORE_MAP,
    _size,
    changed,
    write_yaml,
)

OBJECT_KEY = "demo@demo-exporter==0.1.0"
KEYPOINT_KEY = "demo-body@demo-exporter==0.1.0"


@pytest.fixture(autouse=True)
def private_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(artifacts, "default_hash_cache_path", lambda: tmp_path / "cache" / "hash-cache.json")
    monkeypatch.setattr(artifacts, "download_root", lambda: tmp_path / "cache" / "models")
    monkeypatch.delenv(catalog.USER_ROOT_VARIABLE, raising=False)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "user"


def object_sidecar() -> dict[str, Any]:
    sidecar = BASES["nms"]()
    sidecar["object"]["decode"]["nms"] = {"iou_threshold": 0.5, "score_threshold": 0.01}
    sidecar["sizes"] = {"n": _size("demo", "n", 32, 32, [[3, 3, 4], [3, 3]])}
    return sidecar


def keypoint_sidecar() -> dict[str, Any]:
    sidecar = BASES["simcc"]()
    sidecar["keypoint"]["derived_points"] = {"mid": ["a", "b"]}
    sidecar["sizes"] = {"m": {**_size("demo-body", "m", 16, 12, [[3, 3, 24], [3, 3, 32]]), "score_map": dict(SCORE_MAP)}}
    return sidecar


def put(root: Path, sidecar: dict[str, Any], content: bytes, files: bool = True) -> Path:
    """Write a sidecar with the hash of `content`, and its ONNX files. Return the folder of the sidecar."""
    kind = "keypoint_detectors/demo/body" if "keypoint" in sidecar else "object_detectors/demo"
    folder = root / "detectors" / kind
    folder.mkdir(parents=True, exist_ok=True)
    if "keypoint" in sidecar:
        write_yaml(root / "landmark_schemas" / "Demo3.yaml", {"name": "Demo3", "source": "test", "groups": [{"name": "body", "points": ["a", "b", "c"]}]})
    for size in sidecar["sizes"].values():
        for artifact in size["onnx"]["precision_artifacts"].values():
            artifact["sha256"] = hashlib.sha256(content).hexdigest()
            if files:
                (folder / artifact["filename"]).write_bytes(content)
    write_yaml(folder / f"{sidecar['model_id']}.yaml", sidecar)
    return folder


def frame(value: int, height: int = 32, width: int = 32) -> np.ndarray:
    return np.full((height, width, 3), value, np.uint8)


# ---------------------------------------------------------------------------------------------
# The object detector, the batch loop and the batch conversion
# ---------------------------------------------------------------------------------------------


def test_the_object_detector_runs_a_catalog_entry_on_a_batch_of_images(root: Path) -> None:
    put(root, object_sidecar(), object_model())
    assert get_detector(OBJECT_KEY, root).available
    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)
    assert isinstance(detector, OnnxObjectDetector) and detector.size == "n" and session_batch(detector.session) == 3
    # Four images through a batch-3 session: two groups, and zero tensors fill the second group.
    ones, twos, large, dark = detector.detect([frame(1), frame(2), frame(1, 64, 64), frame(0)])
    np.testing.assert_allclose(ones.boxes, [[2, 2, 10, 10], [20, 20, 30, 30]])
    np.testing.assert_allclose(ones.scores, [0.9, 0.75], rtol=1e-6)
    assert ones.class_indices.tolist() == [0, 0] and detector.classes == ["person"]
    np.testing.assert_allclose(twos.scores, [1.8, 1.5], rtol=1e-6)  # the scores of this graph follow the image
    np.testing.assert_allclose(large.boxes, [[4, 4, 20, 20], [40, 40, 60, 60]])  # the letterbox scale 0.5 is unprojected
    assert dark.boxes.shape == (0, 4) and dark.scores.shape == (0,)
    assert detector.detect([]) == []


def test_the_decode_fields_of_the_sidecar_and_the_caller_control_the_decode(root: Path) -> None:
    put(root, object_sidecar(), object_model())
    sidecar = load_detector_sidecar(OBJECT_KEY, root)
    session = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root).session
    (strict,) = OnnxObjectDetector(sidecar, "n", "fp32", session).detect([frame(1)], min_score=0.8)
    np.testing.assert_allclose(strict.scores, [0.9], rtol=1e-6)
    no_nms = sidecar.object.decode.model_copy(update={"nms": sidecar.object.decode.nms.model_copy(update={"iou_threshold": 0.9})})
    (loose,) = OnnxObjectDetector(sidecar, "n", "fp32", session, no_nms).detect([frame(1)])
    np.testing.assert_allclose(loose.scores, [0.9, 0.8, 0.75], rtol=1e-6)
    with pytest.raises(ValueError, match="no size 'xl'"):
        OnnxObjectDetector(sidecar, "xl", "fp32", session)


PACKED_ROWS = np.array([[[2, 2, 10, 10, 0.5, 0], [3, 3, 11, 11, 0.9, 1], [20, 20, 30, 30, 0.25, 0], [20, 20, 40, 32, 0.75, 0]]], np.float32)
"""Four final rows `[x1, y1, x2, y2, score, class_index]`. The scores do not descend, and row 1 overlaps row 0."""


def none_sidecar() -> dict[str, Any]:
    """The form of an end-to-end detector: the final rows in one `packed_detections` output, with `selection: none`."""
    sidecar = BASES["nms"]()
    sidecar["outputs"] = [{
        "name": "output0", "dtype": {"fp32": "float32"}, "shape": [-1, 4, 6], "semantic": "packed_detections",
        "fields": ["x1", "y1", "x2", "y2", "score", "class_index"],
    }]
    sidecar["object"] = {
        "classes": ["person", "car"],
        "decode": {"selection": "none", "score_field": "score", "class_field": "class_index", "max_detections": 4, "min_score": 0.25},
    }
    sidecar["sizes"] = {"n": _size("demo", "n", 32, 32, [[3, 4, 6]])}
    return sidecar


def test_a_selection_none_sidecar_runs_from_the_catalog_and_keeps_the_row_order(root: Path) -> None:
    put(root, none_sidecar(), tiny_model([3, 3, 32, 32], {"output0": PACKED_ROWS}))
    assert get_detector(OBJECT_KEY, root).available
    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)
    (found,) = detector.detect([frame(1, 64, 64)])
    # Row 2 has score == min_score. No NMS drops row 1, and no sort moves it first. The clamp cuts row 3 at the width 64.
    np.testing.assert_allclose(found.boxes, [[4, 4, 20, 20], [6, 6, 22, 22], [40, 40, 64, 64]])
    np.testing.assert_allclose(found.scores, [0.5, 0.9, 0.75], rtol=1e-6)
    assert found.class_indices.tolist() == [0, 1, 0] and found.keypoints is None
    people = detector.decode.model_copy(update={"keep_classes": ["person"], "clamp_boxes": False, "min_box_size": 20})
    (found,) = OnnxObjectDetector(detector.sidecar, "n", "fp32", detector.session, people).detect([frame(1, 64, 64)], min_score=0.2)
    np.testing.assert_allclose(found.boxes, [[40, 40, 80, 64]])  # row 2 passes the score of the caller, and the size filter drops its 20 x 20 box
    assert found.class_indices.tolist() == [0]


@pytest.mark.parametrize("class_axis", [-1, 1])
def test_a_top_k_sidecar_runs_from_the_catalog_with_each_class_axis(root: Path, class_axis: int) -> None:
    logits = np.array([[[2, -3], [-3, 1], [-3, -3]]], np.float32)  # row 0 is a person, row 1 is a car
    if class_axis == 1:
        logits = logits.swapaxes(1, 2)
    shape = [3, *logits.shape[1:]]
    sidecar = BASES["top_k"]()
    sidecar["outputs"][0]["shape"], sidecar["outputs"][1]["shape"] = [-1, 3, 4], [-1, *shape[1:]]
    sidecar["outputs"][1]["class_axis"] = class_axis
    sidecar["object"]["decode"].update(score_activation="sigmoid", min_score=0.5)
    sidecar["sizes"] = {"n": _size("demo", "n", 32, 32, [[3, 3, 4], shape])}
    put(root, sidecar, tiny_model([3, 3, 32, 32], {"dets": BOXES, "labels": logits}))
    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)
    (found,) = detector.detect([frame(1, 64, 64)])
    np.testing.assert_allclose(found.boxes, [[4, 4, 20, 20], [6, 6, 22, 22]])
    np.testing.assert_allclose(found.scores, 1 / (1 + np.exp([-2.0, -1])), rtol=1e-6)
    assert found.class_indices.tolist() == [0, 1]


PACKED_POINTS = np.array([[
    [4, 4, 0.9, 8, 8, 0.8, 0, 0, 0],  # point c has the score 0: missing
    [5, 5, 0.7, 9, 9, 0.6, 7, 7, 0.5],
    [25, 25, 0.9, 25, 25, 0.9, 25, 25, 0.9],
    [30, 26, 0.9, 40, 30, 0.4, -2, 35, 0.3],  # points b and c are outside the 32 x 32 input
]], np.float32)
"""The packed keypoints `(x, y, score)` of the points a, b and c of each row of `PACKED_ROWS`."""
POSE_ROWS = np.concatenate([PACKED_ROWS, PACKED_POINTS], axis=2)


def pose_sidecar() -> dict[str, Any]:
    """The form of a one-stage pose model: `none_sidecar` with both roles and three packed keypoints in each row."""
    sidecar = none_sidecar()
    sidecar["model_id"], sidecar["role"] = "demo-body", ["object_detector", "keypoint_detector"]
    sidecar["outputs"][0].update(shape=[-1, 4, 15], packed_keypoints={"offset": 6, "components": ["x", "y", "score"]})
    sidecar["keypoint"] = {**keypoint_sidecar()["keypoint"], "estimator_type": "bottom_up", "decode": {"method": "coordinate"}}
    sidecar["sizes"] = {"n": _size("demo-body", "n", 32, 32, [[3, 4, 15]])}
    return sidecar


def test_a_model_with_both_roles_gives_the_boxes_and_the_keypoints_of_each_kept_row_in_one_pass(root: Path) -> None:
    put(root, pose_sidecar(), tiny_model([3, 3, 32, 32], {"output0": POSE_ROWS}))
    detector = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)
    assert isinstance(detector, OnnxObjectDetector)
    (found,) = detector.detect([frame(1, 64, 64)])
    np.testing.assert_allclose(found.scores, [0.5, 0.9, 0.75], rtol=1e-6)  # the rows 0, 1 and 3, as `none_sidecar`
    np.testing.assert_allclose(found.boxes, [[4, 4, 20, 20], [6, 6, 22, 22], [40, 40, 64, 64]])
    points = found.keypoints
    # The keypoints take the unprojection of the boxes (the letterbox scale 0.5). No clamp moves a point into the image.
    np.testing.assert_allclose(points.keypoints, [[[8, 8], [16, 16], [np.nan] * 2], [[10, 10], [18, 18], [14, 14]], [[60, 52], [80, 60], [-4, 70]]])
    np.testing.assert_allclose(points.scores, [[0.9, 0.8, 0], [0.7, 0.6, 0.5], [0.9, 0.4, 0.3]], rtol=1e-6)
    np.testing.assert_array_equal(points.raw_scores, points.scores)  # a `coordinate` size has no score map
    np.testing.assert_allclose(points.derived_keypoints[:, 0], [[12, 12], [14, 14], [70, 56]])
    np.testing.assert_allclose(points.derived_scores[:, 0], [0.8, 0.6, 0.4], rtol=1e-6)

    def changed_decode(**fields: Any) -> Any:
        decode = detector.decode.model_copy(update=fields)
        (result,) = OnnxObjectDetector(detector.sidecar, "n", "fp32", detector.session, decode).detect([frame(1, 64, 64)])
        return result

    # A keypoint row stays or goes with its detection row, in each selection mode.
    cars = changed_decode(keep_classes=["car"])
    assert cars.class_indices.tolist() == [1]
    np.testing.assert_allclose(cars.keypoints.keypoints, [[[10, 10], [18, 18], [14, 14]]])
    nms = changed_decode(selection="nms", nms=NmsSpec(iou_threshold=0.5, score_threshold=0.1, class_agnostic=True))
    np.testing.assert_allclose(nms.scores, [0.9, 0.75], rtol=1e-6)  # row 1 suppresses row 0, and the order is by score
    np.testing.assert_allclose(nms.keypoints.keypoints[:, 0], [[10, 10], [60, 52]])
    (nothing,) = detector.detect([frame(1, 64, 64)], min_score=0.95)
    assert nothing.boxes.shape == (0, 4) and nothing.keypoints.keypoints.shape == (0, 3, 2) and nothing.keypoints.derived_scores.shape == (0, 1)
    assert detector.detect([]) == []


@pytest.mark.parametrize("rows", [0, 4])
@pytest.mark.parametrize("selection", ["none", "hard", "weighted"])
def test_a_model_with_packed_keypoints_gives_an_empty_result_with_no_row_and_with_no_candidate_above_the_threshold(root: Path, rows: int, selection: str) -> None:
    """With 0 rows the model has a dynamic row count and no detection. With 4 rows each candidate goes at the score threshold 0.95."""
    sidecar = pose_sidecar()
    sidecar["outputs"][0].update(shape=[-1, -1, 12], packed_keypoints={"offset": 6, "components": ["x", "y"]})  # the weighted merge takes x and y only
    sidecar["sizes"] = {"n": _size("demo-body", "n", 32, 32, [[3, -1, 12]])}
    decode = sidecar["object"]["decode"]
    del decode["max_detections"]
    if selection == "none":
        decode["min_score"] = 0.95
    else:
        decode.update(selection="nms", nms={"iou_threshold": 0.5, "score_threshold": 0.95, "method": selection})
    put(root, sidecar, tiny_model([3, 3, 32, 32], {"output0": POSE_ROWS[:, :rows, [0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 12, 13]]}))
    (found,) = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root).detect([frame(1, 64, 64)])
    assert (found.boxes.shape, found.scores.shape, found.class_indices.shape) == ((0, 4), (0,), (0,))
    points = found.keypoints
    assert (points.keypoints.shape, points.scores.shape, points.raw_scores.shape) == ((0, 3, 2), (0, 3), (0, 3))
    assert (points.derived_keypoints.shape, points.derived_scores.shape) == ((0, 1, 2), (0, 1))


def test_the_packed_keypoints_use_the_box_space_and_a_packed_row_with_no_score_has_the_score_1() -> None:
    sidecar = pose_sidecar()
    sidecar["outputs"][0].update(shape=[-1, 4, 12], packed_keypoints={"offset": 6, "components": ["y", "x"]})
    sidecar["object"]["decode"].update(box_space="normalized_01", min_score=0.7)
    model = SidecarSpec.model_validate(sidecar)
    rows = np.concatenate([PACKED_ROWS, PACKED_POINTS[..., [1, 0, 4, 3, 7, 6]]], axis=2) / np.float32(32)
    rows[..., 4:6] = PACKED_ROWS[..., 4:6]
    rows[0, 1, 10] = np.nan  # y of point c of row 1
    geometry = resize_geometry(model.input.resize, [32, 32], 64, 64)
    (found,) = decode_objects({"output0": rows}, model, model.object.decode, [geometry])
    np.testing.assert_allclose(found.boxes, [[6, 6, 22, 22], [40, 40, 64, 64]], atol=1e-5)
    np.testing.assert_allclose(found.keypoints.keypoints, [[[10, 10], [18, 18], [np.nan] * 2], [[60, 52], [80, 60], [-4, 70]]], atol=1e-5)
    assert found.keypoints.scores.tolist() == [[1.0, 1.0, 0.0], [1.0, 1.0, 1.0]]


def test_clamp_keypoints_clamps_each_unprojected_keypoint_to_the_source_image_before_the_missing_rule() -> None:
    sidecar = pose_sidecar()
    sidecar["keypoint"]["decode"]["clamp_keypoints"] = True
    model = SidecarSpec.model_validate(sidecar)
    rows = POSE_ROWS.copy()
    rows[0, 1, 6:8] = [np.inf, -np.inf]  # point a of row 1
    rows[0, 1, 12] = np.nan  # x of point c of row 1
    (found,) = decode_objects({"output0": rows}, model, model.object.decode, [resize_geometry(model.input.resize, [32, 32], 64, 64)])
    # An infinite coordinate goes to a bound, so point a of row 1 is not missing. NaN stays, so its point c is missing.
    # The points b and c of the last row were outside the 64 x 64 image.
    np.testing.assert_array_equal(
        found.keypoints.keypoints, [[[8, 8], [16, 16], [np.nan] * 2], [[64, 0], [18, 18], [np.nan] * 2], [[60, 52], [64, 60], [0, 64]]]
    )
    np.testing.assert_allclose(found.keypoints.scores, [[0.9, 0.8, 0], [0.7, 0.6, 0], [0.9, 0.4, 0.3]], rtol=1e-6)  # the clamp changes no score
    np.testing.assert_allclose(found.boxes, [[4, 4, 20, 20], [6, 6, 22, 22], [40, 40, 64, 64]])


def test_a_model_with_both_roles_that_uses_a_section_with_no_decode_gives_no_detector(root: Path) -> None:
    pose = SidecarSpec.model_validate(pose_sidecar())
    with pytest.raises(ValueError, match="demo-body has both roles: OnnxObjectDetector runs it"):
        OnnxKeypointDetector(pose, "n", "fp32", None)
    with pytest.raises(ValueError, match="demo-body: .*post.keypoint.bottom_up"):
        OnnxObjectDetector(SidecarSpec.model_validate(BASES["instance"]()), "n", "fp32", None)


@pytest.mark.parametrize("batch", [1, 2, 5])
def test_the_batch_conversion_at_session_start_gives_a_session_at_the_batch_of_the_request(root: Path, batch: int) -> None:
    put(root, object_sidecar(), object_model())
    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", batch=batch, user_root=root)
    assert session_batch(detector.session) == batch
    results = detector.detect([frame(1), frame(2), frame(1)])
    np.testing.assert_allclose([result.scores[0] for result in results], [0.9, 1.8, 0.9], rtol=1e-6)


def test_the_session_report_names_the_execution_provider_and_the_artifact(root: Path) -> None:
    put(root, object_sidecar(), object_model())
    entry, sidecar = get_detector(OBJECT_KEY, root), load_detector_sidecar(OBJECT_KEY, root)
    session, report = open_session(entry, sidecar, "n", "fp32", execution_provider="cpu", batch=3)
    assert session_batch(session) == 3
    assert (report.requested_ep, report.precision, report.artifact_sha256) == ("cpu", "fp32", entry.artifact("n", "fp32").sha256)
    one_batch = sidecar.model_copy(update={"batching": BatchingSpec(batch=1)})
    with pytest.raises(ValueError, match="no batching.batch_conversion"):
        open_session(entry, one_batch, "n", "fp32", execution_provider="cpu", batch=2)


# ---------------------------------------------------------------------------------------------
# The keypoint detector and the overlay
# ---------------------------------------------------------------------------------------------


def test_the_keypoint_detector_runs_a_top_down_model_on_a_batch_of_crops(root: Path) -> None:
    put(root, keypoint_sidecar(), keypoint_model())
    detector = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)
    assert isinstance(detector, OnnxKeypointDetector) and detector.takes_crops
    assert (detector.point_names, detector.derived_names) == (["a", "b", "c"], ["mid"])
    image = np.random.default_rng(0).integers(0, 256, (120, 100, 3), dtype=np.uint8)
    # The ROI 30 x 40 with expand_ratio 1.25 is a crop of 37.5 x 50, which has the aspect of the 12 x 16 input.
    centres = [(50.0, 60.0), (40.0, 70.0), (60.0, 50.0), (55.0, 65.0)]
    found = detector.detect([image] * 4, [(c_x, c_y, 30.0, 40.0, 0.0) for c_x, c_y in centres])
    assert found.keypoints.shape == (4, 3, 2) and found.scores.shape == (4, 3)
    for index, (c_x, c_y) in enumerate(centres):
        np.testing.assert_allclose(found.keypoints[index, 0], [c_x, c_y], atol=1e-4)
        np.testing.assert_allclose(found.keypoints[index, 1], [c_x - 18.75, c_y - 25], atol=1e-4)
        assert np.isnan(found.keypoints[index, 2]).all()
        np.testing.assert_allclose(found.derived_keypoints[index, 0], [c_x - 9.375, c_y - 12.5], atol=1e-4)
    np.testing.assert_allclose(found.raw_scores, [[3, 2, 0]] * 4)
    # SCORE_MAP is a = 1, b = 0: the mapped score is 1 / (1 + exp(-raw)); a missing point keeps 0.
    mapped = [1 / (1 + np.exp(-3.0)), 1 / (1 + np.exp(-2.0)), 0]
    assert found.scores.dtype == np.float32
    np.testing.assert_allclose(found.scores, [mapped] * 4, rtol=1e-6)
    np.testing.assert_allclose(found.derived_scores, [[mapped[1]]] * 4, rtol=1e-6)
    with pytest.raises(ValueError, match="needs rois"):
        detector.detect([image])
    empty = detector.detect([], [])
    assert empty.keypoints.shape == (0, 3, 2) and empty.derived_scores.shape == (0, 1)


def test_a_graph_output_that_the_sidecar_does_not_list_refuses_no_file_and_is_not_read(root: Path) -> None:
    # The extra output is the first one of the graph: its value 7 would show in a result that read the outputs by their place.
    put(root, BASES["coordinate"](), coordinate_model({"world": np.full((1, 3, 3), 7, np.float32)}))
    detector = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)
    found = detector.detect([frame(255, 120, 100)], [(50.0, 60.0, 30.0, 40.0, 0.0)])
    assert found.present.tolist() == [True] and found.classes.tolist() == [1]
    np.testing.assert_allclose(found.keypoints, [[[50, 60], [31.25, 35], [np.nan] * 2]], atol=1e-4)


def test_the_keypoint_detector_decodes_the_coordinates_the_depth_the_crop_score_and_the_class_of_a_top_down_model(root: Path) -> None:
    put(root, BASES["coordinate"](), coordinate_model())
    detector = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)
    assert isinstance(detector, OnnxKeypointDetector) and detector.takes_crops
    # The crop score is the value of the image / 255, and the class value is 0.6 times it. The ROI is that of the SimCC test.
    found = detector.detect([frame(value, 120, 100) for value in (255, 204, 51)], [(50.0, 60.0, 30.0, 40.0, 0.0)] * 3)
    assert found.present.tolist() == [True, True, False] and found.classes.tolist() == [1, 0, -1]
    np.testing.assert_allclose(found.keypoints[:2], [[[50, 60], [31.25, 35], [np.nan] * 2]] * 2, atol=1e-4)
    # `pixel` with `normalized_01`: z times the model input width 12, and then times the crop width 37.5 / 12, as x.
    np.testing.assert_allclose(found.z[:2], [[9.375, -18.75, np.nan]] * 2)
    assert np.isnan(found.keypoints[2]).all() and np.isnan(found.z[2]).all()
    # A keypoint has no score source: 1.0, and 0 for a missing keypoint and for an instance that is not present.
    assert found.scores.tolist() == found.raw_scores.tolist() == [[1, 1, 0], [1, 1, 0], [0, 0, 0]]
    empty = detector.detect([], [])
    assert (empty.keypoints.shape, empty.z.shape, empty.present.shape, empty.classes.shape) == ((0, 3, 2), (0, 3), (0,), (0,))
    two_d = changed(BASES["coordinate"](), {"keypoint.geometry": "2d", "keypoint.decode.depth_unit": MISSING})
    plain = OnnxKeypointDetector(SidecarSpec.model_validate(two_d), "m", "fp32", detector.session).detect([frame(255, 120, 100)], [(50.0, 60.0, 30.0, 40.0, 0.0)])
    assert plain.z is None and plain.keypoints.shape == (1, 3, 2)


def test_the_keypoint_detector_reads_the_score_of_each_point_from_the_score_component(root: Path) -> None:
    """skellyspecs ADR-4DET: `components` gives the column of each value, and the column `score` is the score and the raw score."""
    scored = changed(BASES["coordinate"](), {
        "outputs.0.components": ["score", "x", "y", "z"], "sizes.m.onnx.output_shapes": [[3, 3, 4], [3, 1], [3, 1]], "keypoint.derived_points": {"mid": ["a", "b"]},
    })
    # The points of `coordinate_model` with the score first. `c` has coordinates and the score 0.
    points = np.array([[[0.75, 0.5, 0.5, 0.25], [0.25, 0, 0, -0.5], [0, 0.25, 0.75, 0.5]]], np.float32)
    put(root, scored, coordinate_model(points=points))
    detector = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)
    found = detector.detect([frame(value, 120, 100) for value in (255, 51)], [(50.0, 60.0, 30.0, 40.0, 0.0)] * 2)
    assert found.present.tolist() == [True, False]
    np.testing.assert_allclose(found.keypoints[0], [[50, 60], [31.25, 35], [np.nan] * 2], atol=1e-4)
    np.testing.assert_allclose(found.z[0], [9.375, -18.75, np.nan])
    # No activation and no score map: the values of the graph. The score 0 makes `c` missing.
    assert found.scores.tolist() == found.raw_scores.tolist() == [[0.75, 0.25, 0], [0, 0, 0]]
    # The derived point `mid` of `a` and `b` has the smaller score of the two.
    assert found.derived_scores.tolist() == [[0.25], [0]]
    empty = detector.detect([], [])
    assert empty.scores.shape == (0, 3) and empty.scores.dtype == found.scores.dtype


def test_the_keypoint_detector_checks_its_model_when_it_is_made(root: Path) -> None:
    put(root, keypoint_sidecar(), keypoint_model())
    put(root, object_sidecar(), object_model())
    sidecar = load_detector_sidecar(KEYPOINT_KEY, root)
    with pytest.raises(ValueError, match="no size 'xl'"):
        OnnxKeypointDetector(sidecar, "xl", "fp32", None)
    with pytest.raises(ValueError, match="demo is not a keypoint detector"):
        OnnxKeypointDetector(load_detector_sidecar(OBJECT_KEY, root), "n", "fp32", None)
    no_map = sidecar.model_copy(update={"sizes": {"m": sidecar.sizes["m"].model_copy(update={"score_map": None})}})
    with pytest.raises(ValueError, match="has no score_map"):
        OnnxKeypointDetector(no_map, "m", "fp32", None)


def test_a_bottom_up_model_takes_the_full_image(root: Path) -> None:
    put(root, keypoint_sidecar(), keypoint_model())
    top_down = load_detector_sidecar(KEYPOINT_KEY, root)
    session = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root).session
    model = top_down.model_copy(update={
        "keypoint": top_down.keypoint.model_copy(update={"estimator_type": "bottom_up"}),
        "input": top_down.input.model_copy(update={"resize": ResizeSpec(method="stretch")}),
    })
    detector = OnnxKeypointDetector(model, "m", "fp32", session)
    assert not detector.takes_crops
    found = detector.detect([frame(7, 160, 120)])
    np.testing.assert_allclose(found.keypoints[0, :2], [[60, 80], [0, 0]])  # the stretch 12 x 16 to 120 x 160
    with pytest.raises(ValueError, match="takes no rois"):
        detector.detect([frame(7)], [(1.0, 1.0, 2.0, 2.0, 0.0)])


def test_clamp_keypoints_also_clamps_the_keypoints_of_a_simcc_model(root: Path) -> None:
    put(root, keypoint_sidecar(), keypoint_model())
    top_down = load_detector_sidecar(KEYPOINT_KEY, root)
    session = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root).session

    def first_points(clamp_keypoints: bool) -> np.ndarray:
        decode = top_down.keypoint.decode.model_copy(update={"clamp_keypoints": clamp_keypoints})
        model = top_down.model_copy(update={
            "keypoint": top_down.keypoint.model_copy(update={"estimator_type": "bottom_up", "decode": decode}),
            "input": top_down.input.model_copy(update={"resize": ResizeSpec(method="letterbox", pad_position="top_left", rounding="half_up")}),
        })
        return OnnxKeypointDetector(model, "m", "fp32", session).detect([frame(7, 40, 120)]).keypoints[0, :2]

    # The letterbox pads below the 12 x 4 image: the first point is in the pad, below the source image of the height 40.
    np.testing.assert_allclose(first_points(False), [[60, 80], [0, 0]])
    np.testing.assert_allclose(first_points(True), [[60, 40], [0, 0]])


def test_the_overlay_groups_come_from_the_parts_and_the_skeleton(root: Path) -> None:
    sidecar = keypoint_sidecar()
    sidecar["keypoint"]["skeletons"].append({"name": "full", "edges": [["a", "b"], ["b", "c"], ["a", "c"]]})
    sidecar["keypoint"]["overlay"] = {
        "skeleton": "full",
        "keypoint_color": [1, 2, 3],
        "parts": {
            "rest": {"edge_color": [0, 255, 0]},
            "picked": {"edges": [["c", "b"]], "edge_color": [255, 0, 0], "edge_thickness": 3, "keypoint_color": [9, 9, 9]},
            "c_side": {"prefix": "c", "edge_color": [0, 0, 255]},
        },
    }
    put(root, sidecar, keypoint_model())
    keypoint = load_detector_sidecar(KEYPOINT_KEY, root).keypoint
    assert overlay_edges(keypoint) == (("a", "b"), ("b", "c"), ("a", "c"))
    groups = {group.name: group for group in overlay_groups(keypoint, ())}
    assert list(groups) == ["rest", "picked", "c_side"]
    assert groups["picked"].edges == (("b", "c"),) and groups["c_side"].edges == (("a", "c"),) and groups["rest"].edges == (("a", "b"),)
    assert (groups["picked"].edge_thickness, groups["picked"].keypoint_color) == (3, (9.0, 9.0, 9.0))
    assert (groups["rest"].edge_thickness, groups["rest"].keypoint_color, groups["rest"].edge_color) == (2, (1.0, 2.0, 3.0), (0.0, 255.0, 0.0))
    no_overlay = keypoint.model_copy(update={"overlay": None})
    assert overlay_edges(no_overlay) == (("a", "b"), ("b", "c")) and overlay_groups(no_overlay, ()) == ()


def test_the_overlay_has_no_edge_of_a_crop_only_point_or_of_a_point_derived_from_one(root: Path) -> None:
    sidecar = keypoint_sidecar()  # the derived point `mid` reads `a` and `b`
    sidecar["keypoint"]["skeletons"][0]["edges"] += [["mid", "a"], ["a", "c"]]
    put(root, sidecar, keypoint_model())
    groups = [{"name": "body", "points": ["a"]}, {"name": "body_crop", "crop_only": True, "points": ["b"]}, {"name": "feet", "points": ["c"]}]
    write_yaml(root / "landmark_schemas" / "Demo3.yaml", {"name": "Demo3", "source": "test", "groups": groups})
    detector = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)
    assert detector.sidecar.crop_only_points == {"b"}
    assert [group.edges for group in detector.overlay_groups] == [(("a", "c"),)]
    # The edges of a pipeline port keep each edge: only a drawing leaves the crop points out.
    assert overlay_edges(detector.sidecar.keypoint) == (("a", "b"), ("b", "c"), ("mid", "a"), ("a", "c"))
    assert overlay_edges(detector.sidecar.keypoint, detector.sidecar.crop_only_points) == (("a", "c"),)


# ---------------------------------------------------------------------------------------------
# The capability check and the download
# ---------------------------------------------------------------------------------------------


def test_a_sidecar_with_a_section_that_the_package_does_not_run_gives_no_detector(root: Path) -> None:
    put(root, changed(keypoint_sidecar(), {"keypoint.estimator_type": "bottom_up"}), b"no graph")
    with pytest.raises(DetectorUnavailableError, match="post.keypoint.bottom_up"):
        create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)


def test_a_missing_file_with_no_url_gives_no_detector(root: Path) -> None:
    put(root, object_sidecar(), object_model(), files=False)
    with pytest.raises(DetectorUnavailableError, match="is not on this system"):
        create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)


def url_sidecar(served: bytes) -> dict[str, Any]:
    sidecar = object_sidecar()
    sidecar["sizes"]["n"]["onnx"]["precision_artifacts"]["fp32"].update(
        url="https://example.org/demo.bin", url_sha256=hashlib.sha256(served).hexdigest()
    )
    return sidecar


@pytest.mark.parametrize("archive", [False, True])
def test_a_session_downloads_a_url_artifact_that_is_not_present(root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, archive: bool) -> None:
    model = object_model()
    served = zipped({"end2end.onnx": model}) if archive else model
    put(root, url_sidecar(served), model, files=False)
    calls: list[str] = []
    monkeypatch.setattr(download, "fetch", fake_fetch(served, calls))
    before = get_detector(OBJECT_KEY, root)
    assert before.available and not before.artifact("n", "fp32").downloaded

    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)
    file = tmp_path / "cache" / "models" / OBJECT_KEY.partition("==")[0] / "0.1.0" / "demo-n_b3_fp32.onnx"
    assert file.read_bytes() == model and [item.name for item in file.parent.iterdir()] == [file.name]
    assert len(detector.detect([frame(1)])[0].scores) == 2

    # The download wrote the record of the hash check cache: the catalog does not read the file again.
    monkeypatch.setattr(artifacts, "file_sha256", lambda path: pytest.fail(f"hashed {path} again"))
    after = get_detector(OBJECT_KEY, root)
    assert after.available and after.artifact("n", "fp32").downloaded and after.artifact("n", "fp32").path == file
    create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)
    assert calls == ["https://example.org/demo.bin"]


# ---------------------------------------------------------------------------------------------
# Threads
# ---------------------------------------------------------------------------------------------


def echo_model() -> bytes:
    """A graph whose output `echo` is its input `input`, with a dynamic batch: ONNX Runtime can give the output the input buffer."""
    helper, proto = onnx.helper, onnx.TensorProto
    graph = helper.make_graph(
        [helper.make_node("Identity", ["input"], ["echo"])], "echo",
        [helper.make_tensor_value_info("input", proto.FLOAT, ["N", 3, 32, 32])], [helper.make_tensor_value_info("echo", proto.FLOAT, ["N", 3, 32, 32])],
    )
    return helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)], ir_version=8).SerializeToString()


def test_an_output_of_the_batch_loop_does_not_change_when_the_next_call_writes_the_batch() -> None:
    """The batch of `BatchPreprocessor` is the array of its next call: no output of `run_batches` can share its memory."""
    from skellytracker.core.detectors.models.inference import run_batches
    from skellytracker.core.detectors.processing.pre.preprocess import BatchPreprocessor
    from skellytracker.core.eps import build_session
    from skellytracker.core.model_spec.model import SidecarSpec

    sidecar = SidecarSpec.model_validate(object_sidecar())
    sidecar = sidecar.model_copy(update={"outputs": [sidecar.outputs[0].model_copy(update={"name": "echo"})]})
    session, _ = build_session(echo_model(), execution_provider="cpu")
    preprocessor = BatchPreprocessor(sidecar, "n", "fp32")
    batch, _ = preprocessor.preprocess([frame(1), frame(2), frame(3)])
    first = run_batches(session, sidecar, batch)["echo"]
    kept = first.copy()
    assert np.array_equal(first, batch) and not np.shares_memory(first, batch)
    second_batch, _ = preprocessor.preprocess([frame(9), frame(8), frame(7)])
    assert np.shares_memory(batch, second_batch) and not np.array_equal(batch, kept)  # the next call wrote the batch
    assert np.array_equal(first, kept)


def test_a_result_that_the_caller_keeps_does_not_change_at_the_next_call(root: Path) -> None:
    put(root, object_sidecar(), object_model())
    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)
    first = detector.detect([frame(1), frame(2)])
    kept = [(found.boxes.copy(), found.scores.copy()) for found in first]
    detector.detect([frame(3), frame(4), frame(5)])
    for found, (boxes, scores) in zip(first, kept, strict=True):
        assert np.array_equal(found.boxes, boxes) and np.array_equal(found.scores, scores)
    put(root, keypoint_sidecar(), keypoint_model())
    keypoints = create_onnx_detector(KEYPOINT_KEY, execution_provider="cpu", user_root=root)
    image = np.random.default_rng(0).integers(0, 256, (120, 100, 3), dtype=np.uint8)
    found = keypoints.detect([image] * 2, [(50.0, 60.0, 30.0, 40.0, 0.0), (40.0, 70.0, 30.0, 40.0, 0.0)])
    kept_points = found.keypoints.copy()
    keypoints.detect([image], [(60.0, 50.0, 30.0, 40.0, 0.5)])
    assert np.array_equal(found.keypoints, kept_points, equal_nan=True)


def test_a_detector_made_on_one_thread_runs_on_other_threads_and_closes_from_an_other_thread(root: Path) -> None:
    put(root, object_sidecar(), object_model())
    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda value: detector.detect([frame(value)] * 4), [1, 2] * 8))
        for value, found in zip([1, 2] * 8, results, strict=True):
            np.testing.assert_allclose([item.scores[0] for item in found], [0.9 * value] * 4, rtol=1e-6)
        pool.submit(detector.close).result()  # after each run ended
    assert detector.session is None


class FailingSession:
    """A session whose `run` raises `error`. Each other attribute is the attribute of `session`."""

    def __init__(self, session: Any, error: Exception) -> None:
        self.session, self.error = session, error

    def __getattr__(self, name: str) -> Any:
        return getattr(self.session, name)

    def run(self, *args: Any, **kwargs: Any) -> Any:
        raise self.error


def test_a_detect_call_raises_vram_exhaustion_error_for_an_out_of_memory_error_and_passes_each_other_error_through(root: Path) -> None:
    put(root, object_sidecar(), object_model())
    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)
    real = detector.session
    detector.session = FailingSession(real, RuntimeError("Failed to allocate memory for requested buffer of size 1073741824"))
    with pytest.raises(VRAMExhaustionError, match="during a call"):
        detector.detect([frame(1)])
    other = RuntimeError("Invalid rank for input: images")
    detector.session = FailingSession(real, other)
    with pytest.raises(RuntimeError) as raised:
        detector.detect([frame(1)])
    assert raised.value is other


def test_a_close_during_a_detect_call_lets_the_call_end_and_a_later_call_raises_one_clear_error(root: Path) -> None:
    put(root, object_sidecar(), object_model())
    detector = create_onnx_detector(OBJECT_KEY, execution_provider="cpu", user_root=root)

    class ClosesInTheRun:
        """The session of the detector, with a `close` of the detector in the middle of each run."""

        def __init__(self, session: Any) -> None:
            self.get_inputs, self.get_outputs, self.session = session.get_inputs, session.get_outputs, session

        def run(self, names: Any, feed: Any) -> Any:
            detector.close()
            return self.session.run(names, feed)

    detector.session = ClosesInTheRun(detector.session)
    (found,) = detector.detect([frame(1)])
    np.testing.assert_allclose(found.scores, [0.9, 0.75], rtol=1e-6)
    with pytest.raises(RuntimeError, match="the detector of demo is closed"):
        detector.detect([frame(1)])
