"""The taps of a run (`_runtime/taps.py`): a record, then a replay in the COCO input form, on generated ONNX models."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from skellytracker.core.pipelines import (
    Frame,
    SetParamsRefusedError,
    load_pipeline,
    timing,
)
from skellytracker.core.pipelines._runtime import executor
from skellytracker.core.pipelines.run import _start
from skellytracker.tests.pipelines.pipeline_models import (
    KEYPOINT_RAW_SCORES,
    KEYPOINT_SCORES,
    detector_pipeline,
    image,
    isolate,
    port_values,
    tracking_pipeline,
    write_models,
)
from skellytracker.tests.pipelines.test_sessions import MEDIAPIPE

IMAGE_IDS = [11, 5, 7]
VALUES = (1, 0, 2)  # the second image is dark: the detector finds nobody
RECORDS = [
    {"action": "record", "port": "person.boxes", "name": "boxes"},
    {"action": "record", "port": "body.keypoints", "name": "points"},
]


@pytest.fixture(autouse=True)
def private_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    isolate(monkeypatch, tmp_path)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return write_models(tmp_path / "user", graphs=True)


def start(root: Path, data: dict[str, Any], **parameters: Any):
    parameters.setdefault("camera_ids", [0])
    parameters.setdefault("running_mode", "video")
    return _start(load_pipeline(data, user_root=root), user_root=root, **parameters)


def run_frames(run: Any) -> list[dict]:
    """Run the frames of `VALUES`. Each item is the result of the camera with the port values (`<node>.<port>`) of the call."""
    found = []
    with run:
        for index, value in enumerate(VALUES):
            found.append({**run.process(Frame(image(value), index)), **port_values(run)})
    return found


def record_config(**person_params: Any) -> dict[str, Any]:
    return {**detector_pipeline(max_instances=2, **person_params), "instrumentation": {"taps": RECORDS}}


def replay_config(port: str = "person.boxes", name: str = "boxes", **person_params: Any) -> dict[str, Any]:
    """Return a config that replays one port of `person`. Its outputs need no port of `person` that is not replayed."""
    data = detector_pipeline(max_instances=2, **person_params)
    data["instrumentation"] = {"taps": [{"action": "replay", "port": port, "name": name}]}
    return data


@pytest.fixture
def taps(root: Path, tmp_path: Path) -> Path:
    """A tap folder with the three record taps of a run in the COCO input form."""
    run_frames(start(root, record_config(), image_ids=IMAGE_IDS, tap_dir=tmp_path / "taps"))
    return tmp_path / "taps"


def lines_of(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_lines(path: Path, lines: list[dict]) -> None:
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")


def edit_manifest(folder: Path, change: Any) -> None:
    manifest = json.loads((folder / "tap.json").read_text(encoding="utf-8"))
    change(manifest)
    (folder / "tap.json").write_text(json.dumps(manifest), encoding="utf-8")


# ---------------------------------------------------------------------------------------------
# Record
# ---------------------------------------------------------------------------------------------


def test_a_record_tap_writes_one_line_for_each_present_row_with_image_id_frame_index_camera_id_and_row(root: Path, taps: Path) -> None:
    boxes = lines_of(taps / "boxes" / "boxes.jsonl")
    # The images 11 and 7 have two rows each. The dark image 5 has no line.
    assert [(line["image_id"], line["frame_index"], line["camera_id"], line["row"]) for line in boxes] == [(11, 0, 0, 0), (11, 0, 0, 1), (7, 2, 0, 0), (7, 2, 0, 1)]
    assert set(boxes[0]) == {"image_id", "frame_index", "camera_id", "row", "box", "bbox", "score", "class"}
    assert boxes[0]["box"] == [6.0, 6.0, 8.0, 8.0, 0.0] and boxes[0]["score"] == pytest.approx(0.9)  # `score` is the instance score
    assert (boxes[0]["class"], boxes[0]["bbox"]) == ("person", [2.0, 2.0, 8.0, 8.0])  # `class` in place of `category_id`; bbox is x, y, w, h
    assert [line["score"] for line in boxes] == pytest.approx([0.9, 0.75, 1.8, 1.5])
    points = lines_of(taps / "points" / "keypoints.jsonl")
    assert len(points) == 4 and points[1]["score"] == pytest.approx(0.75)  # the instance score of the row, with no rescoring
    assert points[0]["keypoints"][:3] == pytest.approx([6.0, 6.0, KEYPOINT_SCORES[0]]) and points[0]["keypoints"][6:] == [None, None, 0.0]  # a missing point
    assert points[0]["raw_score"] == pytest.approx(KEYPOINT_RAW_SCORES)  # the raw score of each point; 0 for the missing point


def test_tap_json_has_each_field_of_the_spec_and_is_written_last_through_a_rename(root: Path, tmp_path: Path) -> None:
    run = start(root, record_config(), image_ids=IMAGE_IDS, tap_dir=tmp_path / "taps")
    run.process(Frame(image(1), 0))
    folder = tmp_path / "taps" / "boxes"
    assert [path.name for path in folder.iterdir()] == ["boxes.jsonl"]  # no `tap.json`: a partial record
    run.close()
    assert sorted(path.name for path in folder.iterdir()) == ["boxes.jsonl", "tap.json"]
    manifest = json.loads((folder / "tap.json").read_text(encoding="utf-8"))
    config = load_pipeline(record_config(), user_root=root)
    assert list(manifest) == [
        "schema", "skellytracker_version", "run_id", "port", "port_type", "point_names", "class_names", "geometry", "upstream_sha256",
        "nodes", "image_list_sha256", "camera_ids", "running_mode", "pipeline_sha256", "record_count",
    ]
    assert (manifest["schema"], manifest["port"], manifest["port_type"]) == ("skellytracker.tap/1", "person.boxes", "boxes")
    assert (manifest["class_names"], manifest["point_names"], manifest["geometry"]) == (["person"], None, None)
    assert manifest["upstream_sha256"] == timing.upstream_sha256(config, "person") and manifest["pipeline_sha256"] == timing.pipeline_sha256(config)
    assert manifest["image_list_sha256"] == timing.image_list_sha256(IMAGE_IDS)
    assert (manifest["camera_ids"], manifest["running_mode"], manifest["record_count"]) == ([0], "video", 2)
    (item,) = manifest["nodes"]  # the tapped node and its upstream nodes, as in the timing header
    assert tuple(item) == timing.NODE_ITEM_FIELDS and item["id"] == "person" and len(item["artifact_sha256"]) == 64 and item["execution"]["used_ep"] == "cpu"
    points = json.loads((tmp_path / "taps" / "points" / "tap.json").read_text(encoding="utf-8"))
    assert (points["point_names"], points["geometry"], points["class_names"]) == (["body/a", "body/b", "body/c"], "2d", None)
    assert [node["id"] for node in points["nodes"]] == ["body", "person"] and points["upstream_sha256"] == timing.upstream_sha256(config, "body")


def test_the_image_id_of_a_video_record_is_frame_index_times_the_camera_count_plus_the_camera_index(root: Path, tmp_path: Path) -> None:
    with start(root, record_config(), camera_ids=["a", "b"], tap_dir=tmp_path / "taps") as run:
        for index in (0, 3):
            run.process_batch({"a": Frame(image(1), index), "b": Frame(image(1), index)})
    lines = lines_of(tmp_path / "taps" / "boxes" / "boxes.jsonl")
    assert [(line["frame_index"], line["camera_id"], line["image_id"]) for line in lines if line["row"] == 0] == [(0, "a", 0), (0, "b", 1), (3, "a", 6), (3, "b", 7)]
    assert json.loads((tmp_path / "taps" / "boxes" / "tap.json").read_text(encoding="utf-8"))["image_list_sha256"] is None


def test_v_pipeline_taps_2_a_run_of_a_file_with_a_tap_must_have_a_tap_folder(root: Path) -> None:
    with pytest.raises(ValueError, match="V-pipeline.taps-2"):
        start(root, record_config())


def test_v_pipeline_taps_5_a_record_tap_refuses_a_folder_that_is_not_empty(root: Path, taps: Path) -> None:
    with pytest.raises(ValueError, match="V-pipeline.taps-5.*boxes"):
        start(root, record_config(), image_ids=IMAGE_IDS, tap_dir=taps)
    (taps / "empty" / "boxes").mkdir(parents=True)  # a folder that exists and is empty is good
    start(root, record_config(), image_ids=IMAGE_IDS, tap_dir=taps / "empty").close()


def test_a_flag_tap_has_one_line_for_each_frame_and_camera_and_a_replay_gives_the_flag(root: Path, tmp_path: Path) -> None:
    """A flag port has no rows: `flag.jsonl` has `true` or `false` for each frame and camera (ADR-9HTX item 19)."""
    folder = tmp_path / "taps"
    data = {**tracking_pipeline(), "instrumentation": {"taps": [{"action": "record", "port": "trigger.redetect", "name": "need"}]}}
    recorded = run_frames(start(root, data, image_ids=IMAGE_IDS, tap_dir=folder))
    lines = lines_of(folder / "need" / "flag.jsonl")
    assert [(line["image_id"], line["frame_index"], line["camera_id"], line["flag"]) for line in lines] == [
        (image_id, index, 0, result["trigger.redetect"]) for index, (image_id, result) in enumerate(zip(IMAGE_IDS, recorded, strict=True))
    ]
    assert all(set(line) == {"image_id", "frame_index", "camera_id", "flag"} for line in lines) and lines[0]["flag"] is True
    manifest = json.loads((folder / "need" / "tap.json").read_text(encoding="utf-8"))
    assert (manifest["port_type"], manifest["record_count"], manifest["point_names"]) == ("flag", 3, None)
    data["instrumentation"]["taps"][0]["action"] = "replay"
    replayed = run_frames(start(root, data, image_ids=IMAGE_IDS, tap_dir=folder))
    assert [result["trigger.redetect"] for result in replayed] == [result["trigger.redetect"] for result in recorded]
    assert [result["node_ran"] for result in replayed] == [result["node_ran"] for result in recorded]
    write_lines(folder / "need" / "flag.jsonl", lines[:2])  # a flag is never empty, so a replay needs each frame
    with pytest.raises(ValueError, match="V-pipeline.taps-4: the replay tap 'need' has no flag line for the frame 2"):
        start(root, data, image_ids=IMAGE_IDS, tap_dir=folder)
    write_lines(folder / "need" / "flag.jsonl", [*lines, lines[0]])
    with pytest.raises(ValueError, match="V-pipeline.taps-4: .*one time for each frame and camera"):
        start(root, data, image_ids=IMAGE_IDS, tap_dir=folder)


@pytest.mark.parametrize(("data", "port", "match"), [
    (MEDIAPIPE, "holistic.keypoints", "3d keypoints port"),
])
def test_a_start_refuses_a_tap_of_a_port_whose_file_form_no_text_fixes(root: Path, tmp_path: Path, data: dict, port: str, match: str) -> None:
    data = {**data, "instrumentation": {"taps": [{"action": "record", "port": port, "name": "tap"}]}}
    with pytest.raises(ValueError, match=match):
        start(root, data, tap_dir=tmp_path / "taps", running_mode="video")


# ---------------------------------------------------------------------------------------------
# Replay
# ---------------------------------------------------------------------------------------------


def test_v_pipeline_running_10_set_params_refuses_a_node_upstream_of_a_replay_tap(root: Path, tmp_path: Path) -> None:
    data = {**tracking_pipeline(), "instrumentation": {"taps": [{"action": "record", "port": "trigger.redetect", "name": "need"}]}}
    run_frames(start(root, data, image_ids=IMAGE_IDS, tap_dir=tmp_path / "taps"))
    data["instrumentation"]["taps"][0]["action"] = "replay"
    refused = pytest.raises(SetParamsRefusedError, match="V-pipeline.running-10: the replay tap 'need'")
    with start(root, data, image_ids=IMAGE_IDS, tap_dir=tmp_path / "taps") as run, refused:
        run.set_params("trigger", {"max_frames_without_redetect": 5})


def test_a_replay_puts_each_line_in_its_row_and_the_replayed_node_does_not_run(root: Path, tmp_path: Path) -> None:
    recorded = run_frames(start(root, record_config(), image_ids=IMAGE_IDS, tap_dir=tmp_path / "taps"))
    run = start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=tmp_path / "taps")
    assert "person" not in run._executor.models and len(run._executor.sessions.opened) == 1  # no session for the replayed node
    assert [run.models["person"][field] for field in ("execution_provider", "device", "cpu_threads", "cpu_nodes", "cpu_op_types")] == [None] * 5
    replayed = run_frames(run)
    for before, after in zip(recorded, replayed, strict=True):
        # `node_ran` is false for the replayed node. `body` runs on the replayed boxes, and not on the image with no row.
        assert after["node_ran"] == {"person": False, "body": before["node_ran"]["body"]}
        for field in ("boxes", "instance_score", "class_index", "present"):
            np.testing.assert_array_equal(getattr(after["person.boxes"], field), getattr(before["person.boxes"], field))
        np.testing.assert_array_equal(after["body.keypoints"].xy, before["body.keypoints"].xy)
        np.testing.assert_array_equal(after["body.keypoints"].instance_score, before["body.keypoints"].instance_score)
        # A node whose outputs are all replayed did not run, so the delivered boxes have `detector_ran` false.
        assert before["boxes"].detector_ran.tolist() == [True, True] and after["boxes"].detector_ran.tolist() == [False, False]
    assert [result["node_ran"]["body"] for result in replayed] == [True, False, True]


def test_a_replay_of_boxes_gets_the_class_index_from_the_class_name_and_a_keypoints_replay_gives_the_points(root: Path, taps: Path) -> None:
    lines = lines_of(taps / "boxes" / "boxes.jsonl")
    lines[1]["class"] = None  # a row with no class
    write_lines(taps / "boxes" / "boxes.jsonl", lines)
    (first, dark, _) = run_frames(start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps))
    assert first["person.boxes"].class_index.tolist() == [0, -1] and first["person.boxes"].present.tolist() == [True, True]
    np.testing.assert_allclose(first["person.boxes"].boxes, [[6, 6, 8, 8, 0], [25, 25, 10, 10, 0]])
    np.testing.assert_allclose(first["person.boxes"].instance_score, [0.9, 0.75], rtol=1e-6)
    assert first["node_ran"]["person"] is False and not dark["person.boxes"].present.any()
    data = detector_pipeline(max_instances=2)
    data["outputs"] = {"wholebody": "body.keypoints"}
    data["instrumentation"] = {"taps": [{"action": "replay", "port": "body.keypoints", "name": "points"}]}
    run = start(root, data, image_ids=IMAGE_IDS, tap_dir=taps)
    assert run._executor.sessions.opened == {}  # the upstream nodes of the replayed port do not run
    (points, _, _) = run_frames(run)
    np.testing.assert_allclose(points["body.keypoints"].xy[:, 0], [[6, 6], [25, 25]])
    assert np.isnan(points["body.keypoints"].xy[:, 2]).all()
    np.testing.assert_allclose(points["body.keypoints"].score, [KEYPOINT_SCORES] * 2, rtol=1e-6)
    np.testing.assert_allclose(points["body.keypoints"].raw_score, [KEYPOINT_RAW_SCORES] * 2, rtol=1e-6)
    assert points["node_ran"] == {"person": False, "body": False}


def test_v_pipeline_running_5_a_node_that_runs_must_have_no_replayed_output_port(root: Path, taps: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Only a one-stage model has a second output port that can make it run. The test models have none, so the test makes `person` run.
    monkeypatch.setattr(executor, "running_nodes", lambda *arguments: {"person", "body"})
    with pytest.raises(ValueError, match="V-pipeline.running-5: the node person runs, but its output port person.boxes is replayed"):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)


def test_v_pipeline_taps_3_a_replay_refuses_a_tap_with_no_tap_json_and_a_tap_with_a_null_image_list(root: Path, tmp_path: Path, taps: Path) -> None:
    (taps / "boxes" / "tap.json").rename(taps / "boxes" / "tap.json.away")
    with pytest.raises(ValueError, match="V-pipeline.taps-3.*has no tap.json"):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)
    with pytest.raises(ValueError, match="V-pipeline.taps-3.*has no tap.json"):
        start(root, replay_config(name="absent"), image_ids=IMAGE_IDS, tap_dir=taps)
    run_frames(start(root, record_config(), tap_dir=tmp_path / "video"))  # a record with no COCO input
    for image_ids in (IMAGE_IDS, None):
        with pytest.raises(ValueError, match="V-pipeline.taps-3.*image_list_sha256: null"):
            start(root, replay_config(), image_ids=image_ids, tap_dir=tmp_path / "video")


@pytest.mark.parametrize(("parameters", "person_params", "field"), [
    ({"image_ids": [11, 5, 8]}, {}, "image_list_sha256"),
    ({"image_ids": None}, {}, "image_list_sha256"),
    ({"camera_ids": [1]}, {}, "camera_ids"),
    ({"running_mode": "image"}, {}, "running_mode"),
    ({}, {"object_decode": {"min_score": 0.5}}, "upstream_sha256"),
])
def test_v_pipeline_taps_3_a_replay_refuses_a_tap_that_does_not_agree_with_the_run(
    root: Path, taps: Path, parameters: dict, person_params: dict, field: str,
) -> None:
    with pytest.raises(ValueError, match=f"V-pipeline.taps-3.*does not agree with the run in `{field}`"):
        start(root, replay_config(**person_params), **{"image_ids": IMAGE_IDS, "tap_dir": taps, **parameters})


@pytest.mark.parametrize(("change", "field"), [
    (lambda manifest: manifest.update(schema="skellytracker.tap/0"), "schema"),
    (lambda manifest: manifest.update(port="body.keypoints"), "port"),
    (lambda manifest: manifest.update(port_type="keypoints"), "port_type"),
    (lambda manifest: manifest["nodes"][0].update(sidecar_sha256="0" * 64), "sidecar_sha256` of the node person"),
    (lambda manifest: manifest["nodes"][0].update(artifact_sha256="0" * 64), "artifact_sha256` of the node person"),
    (lambda manifest: manifest["nodes"][0]["execution"].update(used_ep="cuda"), "used_ep` of the node person"),
])
def test_v_pipeline_taps_3_a_replay_compares_each_match_field_of_tap_json(root: Path, taps: Path, change: Any, field: str) -> None:
    edit_manifest(taps / "boxes", change)
    with pytest.raises(ValueError, match=f"V-pipeline.taps-3.*does not agree with the run in `{field}"):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)


def write_external_boxes(taps: Path, **changes: Any) -> None:
    """Replace the manifest of the boxes with one that another program writes: only the match fields and the source."""
    manifest = json.loads((taps / "boxes" / "tap.json").read_text(encoding="utf-8"))
    needed = {name: manifest[name] for name in ("schema", "port", "port_type", "image_list_sha256", "camera_ids", "running_mode")}
    (taps / "boxes" / "tap.json").write_text(json.dumps({**needed, "external_source": "hand labels", **changes}), encoding="utf-8")


def test_a_replay_takes_boxes_from_outside_a_run_and_each_file_of_the_run_names_their_source(root: Path, taps: Path, tmp_path: Path) -> None:
    write_external_boxes(taps)
    data = replay_config(object_decode={"min_score": 0.5})  # not the params of the record: no node of the run made the boxes
    data["instrumentation"]["taps"].append({"action": "record", "port": "body.keypoints", "name": "outside-points"})
    results = run_frames(start(root, data, image_ids=IMAGE_IDS, tap_dir=taps, timing="on", timing_sink=tmp_path / "timing.jsonl"))
    np.testing.assert_allclose(results[0]["person.boxes"].boxes, [[6, 6, 8, 8, 0], [25, 25, 10, 10, 0]])
    assert results[0]["node_ran"] == {"person": False, "body": True}
    header = lines_of(tmp_path / "timing.jsonl")[0]
    points = json.loads((taps / "outside-points" / "tap.json").read_text(encoding="utf-8"))
    for nodes in (header["nodes"], points["nodes"]):
        assert {item["id"]: item["external_source"] for item in nodes} == {"person": "hand labels", "body": None}
    # The points of that run are not points of the models of the file.
    data["outputs"] = {"wholebody": "body.keypoints"}
    data["instrumentation"] = {"taps": [{"action": "replay", "port": "body.keypoints", "name": "outside-points"}]}
    with pytest.raises(ValueError, match="V-pipeline.taps-3.*the boxes of the node person came from outside: 'hand labels'"):
        start(root, data, image_ids=IMAGE_IDS, tap_dir=taps)


@pytest.mark.parametrize("field", ["schema", "port", "port_type", "image_list_sha256", "camera_ids", "running_mode"])
def test_v_pipeline_taps_3_a_replay_compares_the_other_fields_of_boxes_from_outside_a_run(root: Path, taps: Path, field: str) -> None:
    write_external_boxes(taps, **{field: "other"})
    with pytest.raises(ValueError, match=f"V-pipeline.taps-3.*does not agree with the run in `{field}`"):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)


def test_v_pipeline_taps_6_a_replay_checks_the_rows_of_boxes_from_outside_a_run(root: Path, taps: Path) -> None:
    write_external_boxes(taps)
    lines = lines_of(taps / "boxes" / "boxes.jsonl")
    lines[0]["row"] = 2
    write_lines(taps / "boxes" / "boxes.jsonl", lines)
    with pytest.raises(ValueError, match="V-pipeline.taps-6.*`row` is 2"):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)


@pytest.mark.parametrize("source", ["", " ", True, 5])
def test_v_pipeline_taps_8_a_replay_refuses_an_external_source_that_is_not_a_name(root: Path, taps: Path, source: Any) -> None:
    write_external_boxes(taps, external_source=source)
    with pytest.raises(ValueError, match="V-pipeline.taps-8.*must be the name of the source"):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)


def test_v_pipeline_taps_8_only_boxes_can_come_from_outside_a_run(root: Path, taps: Path) -> None:
    edit_manifest(taps / "points", lambda manifest: manifest.update(external_source="hand labels"))
    data = detector_pipeline(max_instances=2)
    data["outputs"] = {"wholebody": "body.keypoints"}
    data["instrumentation"] = {"taps": [{"action": "replay", "port": "body.keypoints", "name": "points"}]}
    with pytest.raises(ValueError, match="V-pipeline.taps-8.*body.keypoints is keypoints; only boxes"):
        start(root, data, image_ids=IMAGE_IDS, tap_dir=taps)


def test_a_replay_takes_a_tap_whose_information_fields_differ(root: Path, taps: Path) -> None:
    def change(manifest: dict) -> None:
        manifest.update(pipeline_sha256="0" * 64, run_id="other", skellytracker_version="0.0.0")
        manifest["nodes"][0]["execution"].update(device="gpu:7", gpu_uuid="GPU-x")

    edit_manifest(taps / "boxes", change)
    start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps).close()


@pytest.mark.parametrize("change", [{"frame_index": 9}, {"camera_id": 1}, {"image_id": 5}])
def test_v_pipeline_taps_4_a_replay_refuses_a_line_of_an_image_that_is_not_an_image_of_the_run(root: Path, taps: Path, change: dict) -> None:
    lines = lines_of(taps / "boxes" / "boxes.jsonl")
    lines[-1].update(change)
    write_lines(taps / "boxes" / "boxes.jsonl", lines)
    with pytest.raises(ValueError, match="V-pipeline.taps-4.*line 4"):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)
    (taps / "boxes" / "boxes.jsonl").unlink()
    with pytest.raises(ValueError, match="V-pipeline.taps-4.*no file boxes.jsonl"):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)


@pytest.mark.parametrize(("edit", "match"), [
    (lambda lines: lines[0].update(row=2), r"line 1: `row` is 2; it must be an integer in \[0, 2\)"),
    (lambda lines: lines[0].update(row=-1), "line 1: `row` is -1"),
    (lambda lines: lines[0].update(row="0"), "line 1: `row` is '0'"),
    (lambda lines: lines[0].update(row=True), "line 1: `row` is True"),
    (lambda lines: lines[1].update(row=0), "line 2: the row 0 occurs twice"),
    (lambda lines: lines.pop(0), "the rows of the frame 0 of the camera 0 are not 0 to 0; the node person is an instance source"),
])
def test_v_pipeline_taps_6_a_replay_refuses_a_bad_row(root: Path, taps: Path, edit: Any, match: str) -> None:
    lines = lines_of(taps / "boxes" / "boxes.jsonl")
    edit(lines)
    write_lines(taps / "boxes" / "boxes.jsonl", lines)
    with pytest.raises(ValueError, match="V-pipeline.taps-6.*" + match):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)


def test_v_pipeline_taps_6_a_port_of_a_fan_out_child_can_have_a_padding_row_before_a_present_row(root: Path, taps: Path) -> None:
    lines = lines_of(taps / "points" / "keypoints.jsonl")
    write_lines(taps / "points" / "keypoints.jsonl", lines[1:])  # image 11 keeps only its row 1; `body` is not an instance source
    data = detector_pipeline(max_instances=2)
    data["outputs"] = {"wholebody": "body.keypoints"}
    data["instrumentation"] = {"taps": [{"action": "replay", "port": "body.keypoints", "name": "points"}]}
    (first, _, _) = run_frames(start(root, data, image_ids=IMAGE_IDS, tap_dir=taps))
    assert first["body.keypoints"].present.tolist() == [False, True] and first["body.keypoints"].instance_score.tolist() == pytest.approx([0.0, 0.75])


def test_v_pipeline_taps_7_a_replay_refuses_a_boxes_line_with_an_unknown_class(root: Path, taps: Path) -> None:
    lines = lines_of(taps / "boxes" / "boxes.jsonl")
    lines[2]["class"] = "cat"
    write_lines(taps / "boxes" / "boxes.jsonl", lines)
    with pytest.raises(ValueError, match=r"V-pipeline.taps-7.*line 3: the class .* is not a name of the class names \['person'\]"):
        start(root, replay_config(), image_ids=IMAGE_IDS, tap_dir=taps)
