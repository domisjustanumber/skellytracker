"""The adapter of skellytracker for the conformance suites of skellyspecs (implementer-guide.md there).

`tests/test_skellyspecs.py` names it to each suite of `[tool.skellyspecs]` in `pyproject.toml`. A
suite calls the functions at the end of this file. They run the package code on the input of the
suite and return plain data. The suite holds each expected value and each comparison.

This file imports nothing of skellyspecs. A `ValueError` of the package is a refusal, and the suite
reads its rule ID. `NotImplementedError` means that the package cannot run the case: the case then
needs a row in `spec_expected.toml`.
"""

from __future__ import annotations

import importlib
import math
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "skellytracker"
SOURCE_VALUE = 200

Runner = Callable[[Any, dict[str, Any]], dict[str, Any] | None]


def package_function(module: str, name: str) -> Any:
    return getattr(importlib.import_module(module), name)


# ---------------------------------------------------------------------------
# The spec processing modules (`processing/pre/` and `processing/post/`)
# ---------------------------------------------------------------------------

PRE = "skellytracker.core.detectors.processing.pre"
POST = "skellytracker.core.detectors.processing.post"
NMS_KEYS = ("iou_threshold", "score_threshold", "class_agnostic", "post_nms_top_k", "method")


def sibling(function: Any, name: str) -> Any:
    """Return another function of the module of `function`."""
    return getattr(sys.modules[function.__module__], name)


def flat_image(case: dict[str, Any], value: int = SOURCE_VALUE) -> np.ndarray:
    return np.full((case["input"]["src_h"], case["input"]["src_w"], 3), value, dtype=np.uint8)


def case_geometry(resize: dict[str, Any], inp: dict[str, Any]) -> Any:
    """The `ResizeGeometry` of the flat `resize` keys of a case, from the resize dispatcher."""
    from skellytracker.core.detectors.processing.pre.preprocess import resize_geometry
    from skellytracker.core.detectors.processing.pre.resize_affine_crop import (
        roi_from_box,
    )
    from skellytracker.core.model_spec.model import ResizeSpec

    fields = {key: resize[key] for key in ("method", "pad_position", "rounding") if key in resize}
    roi = None
    if resize["method"] == "affine_crop":
        policy = {key: resize[key] for key in ("expand_ratio", "maintain_aspect_ratio") if key in resize}
        fields["crop_policy"] = policy
        roi = inp["roi"] if "roi" in inp else roi_from_box(inp["bbox_xyxy"])
    return resize_geometry(
        ResizeSpec(**fields), resize.get("target_size"), inp.get("src_w", 0), inp.get("src_h", 0), roi
    )


def batch_tensor(
    input_spec: Any, pixels: np.ndarray, precision: str = "fp32", target_size: list[int] | None = None, roi: Any = None
) -> np.ndarray:
    """The tensor of one image from `BatchPreprocessor`, the preprocess of the pipelines, in HWC layout."""
    from skellytracker.core.detectors.processing.pre.preprocess import (
        BatchPreprocessor,
        resize_geometry,
    )
    from skellytracker.core.model_spec.model import (
        SidecarSpec,
        SizeInputSpec,
        SizeResizeSpec,
        SizeSpec,
    )

    # `model_construct` checks nothing: a case gives only the input block of a sidecar.
    size = SizeSpec.model_construct(input=SizeInputSpec(shape=[1, 3, -1, -1], resize=SizeResizeSpec(target_size=target_size)))
    preprocessor = BatchPreprocessor(SidecarSpec.model_construct(input=input_spec, sizes={"case": size}), "case", precision)
    if pixels.dtype == np.uint8:
        batch, _ = preprocessor.preprocess([pixels], None if roi is None else [roi])
    else:  # the pixels that a float32 resize leaves: no 8-bit frame gives them, so they go to the step after the resize
        height, width = pixels.shape[:2]
        batch = preprocessor._batch(1, (3, height, width))
        preprocessor._write(0, pixels, resize_geometry(input_spec.resize, None, width, height))
    return batch[0].transpose(1, 2, 0)


def border_input(method: str, **fields: Any) -> Any:
    """The input block of a `border` case, with the pixels of the resized image as the tensor."""
    from skellytracker.core.model_spec.model import InputSpec, ResizeSpec

    return InputSpec(name="input", dtype={"fp32": "uint8"}, color_format="bgr", normalization="none", resize=ResizeSpec(method=method, **fields))


def letterbox_geometry_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    if "function" in case:
        return None
    params, inp = case["params"], case["input"]
    return function(inp["src_w"], inp["src_h"], params["target_size"], params["pad_position"], params["rounding"])


def letterbox_inverse_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    if case.get("function") != "inverse":
        return None
    params, inp = case["params"], case["input"]
    geometry = sibling(function, "letterbox_geometry")(
        inp["src_w"], inp["src_h"], params["target_size"], params["pad_position"], params["rounding"]
    )
    return {"source_xy": function(inp["model_xy"], geometry, inp["src_w"], inp["src_h"]).tolist()}


def new_fit_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `fit` on a flat image: the geometry of a forward case, or pixel (0, 0) of a `border` case."""
    from skellytracker.core.detectors.processing.pre.resize_interpolation import (
        border_values,
    )

    if case.get("function") == "inverse":
        return None
    target = case["params"]["target_size"]
    if case.get("function") == "border":
        pad = case["params"]["pad_value"]
        canvas, _ = function(flat_image(case), target, border_values(pad), cv2.INTER_LINEAR)
        np.testing.assert_array_equal(batch_tensor(border_input("fit", pad_value=pad), flat_image(case), target_size=target), canvas)
        return {"border": canvas[0, 0].tolist()}
    return function(flat_image(case), target, (0.0, 0.0, 0.0), cv2.INTER_LINEAR)[1]


def fit_inverse_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    if case.get("function") != "inverse":
        return None
    inp = case["input"]
    geometry = sibling(function, "fit_geometry")(inp["src_w"], inp["src_h"], case["params"]["target_size"])
    return {"source_xy": function(inp["model_xy"], geometry).tolist()}


def stretch_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    if "function" in case:
        return None
    return function(case["input"]["src_w"], case["input"]["src_h"], case["params"]["target_size"])


def stretch_inverse_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    if case.get("function") != "inverse":
        return None
    inp = case["input"]
    return {"source_xy": function(inp["model_xy"], case["params"]["target_size"], inp["src_w"], inp["src_h"]).tolist()}


def _crop_geometry(crop_geometry: Any, case: dict[str, Any]) -> dict[str, Any]:
    params, inp = case["params"], case["input"]
    roi = inp["roi"] if "roi" in inp else sibling(crop_geometry, "roi_from_box")(inp["bbox_xyxy"])
    return crop_geometry(
        roi, params["target_size"], float(params.get("expand_ratio", 1.25)), params.get("maintain_aspect_ratio", True)
    )


def crop_geometry_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    if "function" in case:
        return None

    geometry = _crop_geometry(function, case)
    return {**geometry, "matrix": geometry["matrix"].tolist()}


def crop_unproject_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    if case.get("function") != "inverse":
        return None
    matrix = _crop_geometry(sibling(function, "crop_geometry"), case)["matrix"]
    return {"source_xy": function(case["input"]["model_xy"], matrix).tolist()}


def affine_crop_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `affine_crop` on the `rows` of a `border` case, or on a black image: pixel (0, 0) of the crop."""
    from skellytracker.core.detectors.processing.pre.resize_interpolation import (
        border_values,
        interpolation_flag,
    )

    if case.get("function") != "border":
        return None
    params, inp = case["params"], case["input"]
    roi = inp["roi"] if "roi" in inp else sibling(function, "roi_from_box")(inp["bbox_xyxy"])
    image = np.repeat(np.asarray(inp["rows"], np.uint8)[:, :, None], 3, axis=2) if "rows" in inp else flat_image(case, 0)
    interpolation = params.get("interpolation", "linear")
    crop, _ = function(
        image,
        roi,
        params["target_size"],
        float(params.get("expand_ratio", 1.25)),
        params.get("maintain_aspect_ratio", True),
        border_values(params.get("pad_value", 0)),
        interpolation_flag(interpolation),
        params.get("border_mode", "constant"),
    )
    policy = {key: params[key] for key in ("expand_ratio", "maintain_aspect_ratio", "pad_value", "border_mode") if key in params}
    resize = border_input("affine_crop", crop_policy=policy, interpolation=interpolation)
    np.testing.assert_array_equal(batch_tensor(resize, image, target_size=params["target_size"], roi=roi), crop)
    return {"border": crop[0, 0].tolist()}


def normalize_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `normalize` on the pixels of a numeric case, with the resolved mode of the spec model."""
    from skellytracker.core.model_spec.model import InputSpec

    if case.get("function") == "none":
        return None
    params = case["params"]
    precision, dtype = params.get("precision", "fp32"), params.get("dtype")
    compute = (params.get("resize") or {}).get("compute_dtype", "uint8")
    pixels = np.asarray(case["input"]["pixels_bgr"], dtype=np.float64)
    if compute == "uint8" and not np.array_equal(pixels, pixels.astype(np.uint8)):
        return None  # these pixels are not an 8-bit image
    spec = InputSpec(
        name="input",
        dtype={precision: dtype or "float32"},
        color_format=params["color_format"],
        normalization=params["normalization"],
        normalization_by_precision=params.get("normalization_by_precision", {}),
    )
    mode = spec.normalization_for(precision)
    values = function(pixels.astype(compute), mode, spec.color_format, dtype)
    np.testing.assert_array_equal(batch_tensor(spec, pixels.astype(compute)[None], precision)[0], values)
    return {
        "resolved_mode": mode if isinstance(mode, str) else "custom",
        "channel_order": spec.color_format,
        "values": values.tolist(),
    }


def resize_limit_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `within_resize_limit` on the two images of a `check_resize` case."""
    if case.get("function") != "check_resize":
        return None
    inp, compute = case["input"], case["params"]["resize"].get("compute_dtype", "uint8")

    difference, within = function(np.asarray(inp["reference"]), np.asarray(inp["result"]), compute)
    return {"max_difference": difference, "within_limit": within}


def simcc_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    x, y = (np.asarray(case["input"][key], dtype=np.float32) for key in ("simcc_x", "simcc_y"))
    result = function(x, y, case["params"]["target_size"])
    return {
        "bins": result["bins"].tolist(),
        "keypoints": result["keypoints"].tolist(),
        "scores": result["scores"].astype(np.float64).tolist(),
    }


def score_map_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `map_scores` on a numeric case of `post.keypoint.score_map`, with the block as a `ScoreMapSpec`."""
    from skellytracker.core.model_spec.model import ScoreMapSpec

    if case.get("function") == "none":
        return None
    params = case["params"]

    raw = np.asarray(case["input"]["raw"], dtype=np.float32)
    scores = function(raw, ScoreMapSpec.model_validate(params["score_map"]), params.get("point_groups"))
    return {"scores": scores.astype(np.float64).tolist()}


def packed_row_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `read_packed_keypoints`, then `decode_row_keypoints`, on the keypoint columns of one packed row.

    The row is in source pixels, so the geometry is the one of `none`: the unprojection changes nothing.
    """
    if "function" in case:
        return None
    from skellytracker.core.detectors.object_detectors.onnx_object_detector import (
        read_packed_keypoints,
    )
    from skellytracker.core.detectors.processing.pre.preprocess import ResizeGeometry
    from skellytracker.core.model_spec.model import (
        KeypointDecodeSpec,
        KeypointSpec,
        ObjectDecodeSpec,
        OutputSpec,
        SidecarSpec,
    )

    components = case["params"]["components"]
    if "z" in components:
        raise NotImplementedError("the package reads no packed z: its capability check refuses a model with 3D packed keypoints")
    output = OutputSpec(
        name="rows", dtype={"fp32": "float32"}, semantic="packed_detections", packed_keypoints={"offset": 0, "components": components}
    )
    # `model_construct` checks nothing: a case gives only the keypoint columns of a row.
    decode = KeypointDecodeSpec(method="coordinate", clamp_keypoints=case["params"].get("clamp_keypoints", False))
    keypoint = KeypointSpec.model_construct(point_names=[], derived_points={}, decode=decode)
    xy, scores = read_packed_keypoints({"rows": np.asarray(case["input"]["row"], dtype=np.float32)}, SidecarSpec.model_construct(outputs=[output]))
    width, height = case["input"].get("src_w", 0), case["input"].get("src_h", 0)
    found = function(
        xy, scores, SidecarSpec.model_construct(keypoint=keypoint), ObjectDecodeSpec.model_construct(box_space="pixel"),
        ResizeGeometry("none", width, height, (height, width), {}),
    )
    return {"coordinates": found.keypoints.tolist(), "scores": found.scores.tolist()}


def coordinate_decode_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    """Run `OnnxKeypointDetector._decode_coordinates` on the output values of one crop."""
    from types import SimpleNamespace

    from skellytracker.core.model_spec.model import (
        KeypointDecodeSpec,
        KeypointSpec,
        OutputSpec,
        SidecarSpec,
    )

    params, inp = case["params"], case["input"]
    names = params.get("binary_class")
    semantics = ["keypoint_coordinates", *(["crop_score"] if "crop_score" in inp else []), *(["binary_class"] if names else [])]
    outputs = [OutputSpec(name=semantic, dtype={"fp32": "float32"}, semantic=semantic) for semantic in semantics]
    outputs[0] = outputs[0].model_copy(update={"components": params.get("components")})
    decode = KeypointDecodeSpec(
        method="coordinate", **{key: params[key] for key in ("coordinate_space", "clamp_keypoints", "depth_unit", "min_crop_score") if key in params}
    )
    # `model_construct` checks nothing: a case gives only the fields that the decode reads.
    keypoint = KeypointSpec.model_construct(
        point_names=[str(index) for index in range(len(inp["output"]))], derived_points={}, decode=decode, geometry=params.get("geometry", "2d"),
    )
    values = {"keypoint_coordinates": [inp["output"]], "crop_score": [[inp.get("crop_score")]], "binary_class": [[inp.get("class_value")]]}
    found = function._decode_coordinates(
        SimpleNamespace(sidecar=SidecarSpec.model_construct(outputs=outputs, keypoint=keypoint)),
        {semantic: np.asarray(values[semantic], dtype=np.float32) for semantic in semantics}, [case_geometry(params["resize"], inp)],
    )
    points = found.keypoints[0] if found.z is None else np.concatenate([found.keypoints[0], found.z[0][:, None]], axis=1)
    name = None if found.classes is None else {1: names["high"], 0: names["low"], -1: None}[int(found.classes[0])]
    return {
        "present": found.present is None or bool(found.present[0]), "class": name, "coordinates": points.tolist(), "scores": found.scores[0].tolist(),
    }


def crop_instance_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    if case.get("function") != "crop_instance":
        return None
    params, inp = case["params"], case["input"]
    names = params.get("binary_class", {})
    points, scores, present, classes = function(
        np.array([inp["keypoints"]], dtype=np.float64),
        [inp["crop_score"]] if "min_crop_score" in params else None, params.get("min_crop_score"),
        [inp["class_value"]] if names else None,
        None if "scores" not in inp else np.array([inp["scores"]], dtype=np.float32),
    )
    name = {1: names.get("high"), 0: names.get("low"), -1: None}[int(classes[0])]
    return {"present": bool(present[0]), "class": name, "coordinates": points[0].tolist(), "scores": scores[0].tolist()}


def depth_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    if case.get("function") != "depth":
        return None
    params = case["params"]
    return {"z": case["input"]["z"] * function(params["depth_unit"], params["scale"], case_geometry(params["resize"], case["input"]))}


def nms_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `decode_nms` on a numeric case. The box space comes from `resize` of the case (ADR-0PK7)."""
    if case.get("function") == "none":
        return None
    return rows_result(function, case, "nms", {"nms": {key: case["params"][key] for key in NMS_KEYS if key in case["params"]}})


def none_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `decode_none` on a numeric case, as `nms_runner`."""
    return None if case.get("function") == "none" else rows_result(function, case, "none", {})


def rows_result(function: Any, case: dict[str, Any], selection: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Run a decode that takes one score for each row: the rows of a packed output, or boxes with scores."""
    from skellytracker.core.model_spec.model import ObjectDecodeSpec

    params, inp = case["params"], case["input"]
    other = {key: value for key, value in params.items() if key not in (*NMS_KEYS, "classes", "input_size", "resize")}
    decode = ObjectDecodeSpec(selection=selection, **fields, **other)
    class_indexes = None
    if "rows" in inp:
        table = np.asarray(inp["rows"], dtype=np.float64).reshape(-1, len(inp["fields"]))
        boxes, scores = table[:, 0:4], table[:, inp["fields"].index(params["score_field"])]
        if params.get("class_field") is not None:
            class_indexes = table[:, inp["fields"].index(params["class_field"])]
    else:
        boxes, scores = inp["boxes"], inp["scores"]
    geometry = case_geometry(params["resize"], inp) if "resize" in params else None
    keypoints = {"keypoints": inp["keypoints"]} if "keypoints" in inp else {}
    found = function(boxes, scores, class_indexes, decode, params["classes"], params.get("input_size", [1, 1]), geometry, **keypoints)
    return selection_result(found, geometry) | ({"keypoints_xy": found["keypoints"].tolist()} if keypoints else {})


def top_k_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `decode_top_k` on a numeric case, as `nms_runner`."""
    from skellytracker.core.model_spec.model import ObjectDecodeSpec

    if case.get("function") == "none":
        return None
    params, inp = case["params"], case["input"]
    decode = ObjectDecodeSpec(selection="top_k", **{key: value for key, value in params.items() if key not in ("classes", "input_size", "resize")})
    geometry = case_geometry(params["resize"], inp) if "resize" in params else None
    return selection_result(function(inp["boxes"], inp["class_logits"], decode, params["classes"], params.get("input_size", [1, 1]), geometry), geometry)


def selection_result(found: dict[str, np.ndarray], geometry: Any) -> dict[str, Any]:
    return {
        "kept_rows": found["rows"].tolist(),
        "scores": found["scores"].tolist(),
        "class_indices": found["class_indices"].tolist(),
        "boxes_xyxy": found["boxes"].tolist(),
        "boxes_space": "model_input" if geometry is None else "source",
    }


def unproject_points_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    params, inp = case["params"], case["input"]
    if "decoded_xy" not in inp:
        return None
    geometry = case_geometry(params["resize"], inp)
    model = sibling(function, "to_model_pixels")(inp["decoded_xy"], params["scale"], geometry.input_size)
    return {"model_xy": model.tolist(), "source_xy": function(inp["decoded_xy"], params["scale"], geometry).tolist()}


def unproject_boxes_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run `unproject_boxes`, then the clamp and the size filter of the object decode, on a box case."""
    from skellytracker.core.detectors.processing.post.object_decode import (
        clamp,
        size_mask,
    )

    params, inp = case["params"], case["input"]
    if "decoded_xyxy" not in inp:
        return None
    geometry = case_geometry(params["resize"], inp)
    corners = np.asarray(inp["decoded_xyxy"], dtype=np.float64).reshape(2, 2)
    model = sibling(function, "to_model_pixels")(corners, params["scale"], geometry.input_size).reshape(4)
    source = function(inp["decoded_xyxy"], params["scale"], geometry)
    output = clamp(source, inp["src_w"], inp["src_h"]) if params.get("clamp_boxes", True) else source
    keep = bool(size_mask(output, params.get("min_box_size")))
    return {"model_xyxy": model.tolist(), "source_xyxy": source.tolist(), "output_xyxy": output.tolist() if keep else None}


# ---------------------------------------------------------------------------
# The glue nodes of the pipeline spec (`core/pipelines/nodes/`)
# ---------------------------------------------------------------------------

NODES = "skellytracker.core.pipelines.nodes"


def node_frame(index: int = 0, timestamp_ms: float | int | None = 0.0, running_mode: str = "video") -> Any:  # beartype refuses an int for float
    from skellytracker.core.pipelines._runtime.context import FrameContext

    stamp = None if running_mode == "image" or timestamp_ms is None else float(timestamp_ms)
    return FrameContext(index, stamp, 640, 480, running_mode)


def executor_stops(function: Any, inputs: dict[str, Any] | list[Any]) -> bool:
    """True when the executor does not call the node, for example for an empty required input. Its output is then empty."""
    from skellytracker.core.pipelines._runtime.executor import Executor
    from skellytracker.core.pipelines._runtime.resolve import ResolvedNode

    node_type = function.__module__.rpartition(".")[2]
    return Executor._stops(ResolvedNode("node", node_type, None, (), {}, {}, None, None), inputs)


def keypoints_info(names: list[str], rows: int, source: str | None = "person", geometry: str | None = "2d") -> Any:
    """The facts of a `keypoints` port with the groups of `names`."""
    from skellytracker.core.pipelines.values import Group, PortInfo

    groups: list[Any] = []
    for column, name in enumerate(names):
        group = name.partition("/")[0]
        if groups and groups[-1].name == group:
            groups[-1] = Group(group, groups[-1].start, groups[-1].count + 1, None)
        else:
            groups.append(Group(group, column, 1, None))
    return PortInfo(
        "keypoints", max_instances=rows, instance_source=source, point_names=tuple(names), groups=tuple(groups), geometry=geometry
    )


def boxes_info(rows: int, source: str | None = "person") -> Any:
    from skellytracker.core.pipelines.values import PortInfo

    return PortInfo("boxes", max_instances=rows, instance_source=source)


def keypoints_value(value: dict[str, Any] | None, info: Any) -> Any:
    """A `keypoints` value from the mapping form of a case. None gives the empty value."""
    from skellytracker.core.pipelines.values import InstanceKeypoints

    if value is None:
        return info.empty()
    rows, points = len(value["present"]), len(info.point_names)
    score = np.array(value["score"], dtype=np.float64).reshape(rows, points)
    return InstanceKeypoints(
        info.point_names,
        np.array(value["xy"], dtype=np.float64).reshape(rows, points, 2),
        score,
        score.copy(),  # a case gives no raw score: raw_score equals score, as for a model with no score map
        np.array(value["instance_score"], dtype=np.float64),
        np.array(value["present"], dtype=bool),
        np.array(value["track_ids"], dtype=np.int64),
        np.array(value["z"], dtype=np.float64).reshape(rows, points) if "z" in value else None,
    )


def keypoints_mapping(value: Any, info: Any) -> dict[str, Any] | None:
    """The mapping form of a `keypoints` value, or None for an empty value."""
    if not value.present.any():
        return None
    # Each input has raw_score = score, so each node that treats raw_score as score keeps them equal (pipeline.outputs item 9).
    np.testing.assert_array_equal(value.raw_score, value.score)
    return {
        "point_names": list(value.point_names),
        "xy": value.xy.tolist(),
        **({} if value.z is None else {"z": value.z.tolist()}),
        "score": value.score.tolist(),
        "instance_score": value.instance_score.tolist(),
        "present": value.present.tolist(),
        "track_ids": value.track_ids.tolist(),
        "instance_source": info.instance_source,
        "geometry": info.geometry,
    }


def xy_keypoints(rows: list[Any], present: list[bool], info: Any, scores: list[Any] | None = None, **row_values: Any) -> Any:
    """A `keypoints` value from rows of [x, y] points. A row can be None or shorter than `P`."""
    from skellytracker.core.pipelines.values import InstanceKeypoints

    out = InstanceKeypoints.empty(info.point_names, info.max_instances, info.geometry)
    for i, row in enumerate(rows):
        if row is None or not present[i]:
            continue
        out.xy[i, : len(row)] = [point[:2] for point in row]
        out.score[i, : len(row)] = out.raw_score[i, : len(row)] = [1.0] * len(row) if scores is None else scores[i]
        out.present[i] = True
        out.instance_score[i] = row_values["instance_score"][i] if "instance_score" in row_values else 0.0
    return out


def boxes_value(rows: list[Any] | None, count: int, scores: list[float] | None = None) -> Any:
    """A `boxes` value from rows of [cx, cy, w, h, rotation] or None. None gives the empty value."""
    from skellytracker.core.pipelines.values import InstanceBoxes

    out = InstanceBoxes.empty(count)
    for i, row in enumerate(rows or []):
        if row is not None:
            out.boxes[i], out.present[i] = row, True
            out.instance_score[i] = 0.0 if scores is None else scores[i]
    return out


def boxes_rows(value: Any) -> list[Any]:
    return [row.tolist() if present else None for row, present in zip(value.boxes, value.present, strict=True)]


def load_runner(function: Any, case: dict[str, Any]) -> dict[str, Any] | None:
    """Run the load checks that need no sidecar on the pipeline file of a load case: the checks of the config model, then the checks of each node.

    The model keys of a load case are placeholders. So each `onnx_model` node gets a model with the role that its inputs
    show, and with the point names that the file uses. The checks of the outputs do not run: they need the groups of the sidecars.
    """
    if case.get("function") != "load":
        return None
    import json
    import re
    from types import SimpleNamespace

    from skellytracker.core.model_spec.landmark_schemas import (
        LandmarkGroup,
        LandmarkSchema,
    )
    from skellytracker.core.model_spec.model import KeypointDecodeSpec, KeypointSpec
    from skellytracker.core.pipelines.config import PipelineConfig

    text = json.dumps(case["input"]["pipeline"])
    resolver = function(PipelineConfig.model_validate(case["input"]["pipeline"]), ROOT)
    resolver._registry = {}
    for node in resolver.config.nodes:
        if node.type != "onnx_model":
            continue
        top_down = "boxes" in node.inputs
        points = list(dict.fromkeys(re.findall(rf'"{node.id}/([^"/@]+)"', text))) or ["point"]
        keypoint = None
        if top_down or "keypoints" in resolver.used_ports(node.id):
            keypoint = KeypointSpec.model_construct(
                point_names=points, landmark_schema=node.id, geometry="2d", decode=KeypointDecodeSpec(method="coordinate"), skeletons=[], overlay=None,
            )
            resolver._registry[node.id] = LandmarkSchema(node.id, "a load case", (LandmarkGroup("group", tuple(points)),), {}, ROOT)
        sidecar = SimpleNamespace(object=SimpleNamespace(classes=["object"]), keypoint=keypoint)
        resolver.models[node.id] = SimpleNamespace(kind="top_down" if top_down else "object", sidecar=sidecar)
    facts = resolver.port_facts()
    for node_id in resolver.order:
        resolver.node_facts(resolver.by_id[node_id], resolver.gather(node_id, facts, "full"))
    return {"loads": True}


LOAD = ("skellytracker.core.pipelines._runtime.resolve", "_Resolver", load_runner)


def first_of_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from skellytracker.core.pipelines.nodes.params import NoParams

    given = case["input"]["values"]
    infos, values = [], []
    for item in given:
        info = None if item is None else keypoints_info(item["point_names"], len(item["present"]), item["instance_source"], item["geometry"])
        infos.append(info)
        values.append(None if item is None else keypoints_value(item, info))
    typed = next(info for info in infos if info is not None)  # each case has a `keypoints` value
    infos = [typed if info is None else info for info in infos]
    values = [typed.empty() if value is None else value for value in values]
    params = NoParams(**case["params"])
    outputs, _ = sibling(function, "output_info")("node", params, infos)
    plan = sibling(function, "prepare")("node", params, infos, outputs)
    value = function(params, values, None, node_frame(), plan)[0]["value"]
    if not value.present.any():
        return {"value": None}
    return {"value": keypoints_mapping(value, infos[next(i for i, item in enumerate(values) if item is value)])}


def union_boxes_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from dataclasses import replace

    from pydantic import ValidationError

    from skellytracker.core.pipelines.nodes.params import UnionBoxesParams
    from skellytracker.core.pipelines.values import InstanceBoxes

    try:
        params = UnionBoxesParams(**case["params"])
    except ValidationError as error:  # the params model is the check of V-pipeline.graph-7, and its error names no rule
        raise ValueError(f"V-pipeline.graph-7: {error}") from error
    if case.get("function") == "output_schema":
        inputs = [replace(boxes_info(params.max_instances, f"source_{i}"), tracked=tracked) for i, tracked in enumerate(case["input"]["tracked"])]
        return {"tracked": sibling(function, "output_info")("node", params, inputs)[0]["boxes"].tracked}
    values = []
    for item in case["input"]["values"]:
        value = InstanceBoxes.empty(len(item or [None]))
        for i, row in enumerate(item or []):
            if row is not None:
                value.boxes[i], value.instance_score[i], value.class_index[i], value.track_ids[i] = (
                    row["box"], row["instance_score"], row["class_index"], row["track_id"],
                )
                value.present[i] = True
        values.append(value)
    infos = [boxes_info(len(value.present), f"source_{i}") for i, value in enumerate(values)]
    info = sibling(function, "output_info")("node", params, infos)[0]["boxes"]
    assert (info.max_instances, info.instance_source) == (params.max_instances, "node")
    assert not executor_stops(function, values)
    frame = node_frame(running_mode=case["input"].get("running_mode", "video"))
    out = function(params, values, None, frame)[0]["boxes"]
    if not out.present.any():
        return {"boxes": None}
    return {"boxes": [
        {"box": out.boxes[i].tolist(), "instance_score": float(out.instance_score[i]), "class_index": int(out.class_index[i]),
         "track_id": int(out.track_ids[i])} if out.present[i] else None
        for i in range(len(out.present))
    ]}


def unique_keypoints_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from skellytracker.core.pipelines.nodes.params import UniqueKeypointsParams

    params = UniqueKeypointsParams(**case["params"])
    rows = case["input"]["keypoints"] or [None]
    info = keypoints_info(case["input"]["point_names"], len(rows))
    outputs, _ = sibling(function, "output_info")("node", params, {"keypoints": info})
    assert outputs["keypoints"] == info
    value = info.empty()
    for i, row in enumerate(rows):
        if row is not None:
            value.xy[i], value.present[i] = row["xy"], True
    if executor_stops(function, {"keypoints": value}):
        return {"present": None}
    plan = sibling(function, "prepare")("node", params, {"keypoints": info}, outputs)
    return {"present": function(params, {"keypoints": value}, None, node_frame(), plan)[0]["keypoints"].present.tolist()}


def assign_keypoints_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from skellytracker.core.pipelines.nodes.params import AssignKeypointsParams

    inp = case["input"]
    infos, values = {}, {}
    for name in ("target", "source"):
        item = inp[name] or {}
        rows = len(item["present"]) if item else 1
        infos[name] = keypoints_info(inp[f"{name}_names"], rows, item.get("instance_source", name), item.get("geometry", "2d"))
        values[name] = keypoints_value(inp[name], infos[name])
    params, canonical = AssignKeypointsParams(**case["params"]), inp.get("canonical")
    outputs, _ = sibling(function, "output_info")("node", params, infos, canonical)
    if executor_stops(function, values):
        return {"keypoints": None}
    plan = sibling(function, "prepare")("node", params, infos, outputs, canonical)
    result = function(params, values, None, node_frame(), plan)[0]["keypoints"]
    return {"keypoints": keypoints_mapping(result, outputs["keypoints"])}


def merge_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    """The node `merge`: the layout, the canonical names, the schemas and the regions of a case are the facts that the load gives."""
    import dataclasses

    from skellytracker.core.pipelines.nodes.params import MERGE_PARTS, MergeParams
    from skellytracker.core.pipelines.values import Group, PortInfo

    inp = case["input"]
    given = [inp.get(name) for name in ("body", *MERGE_PARTS) if inp.get(name)]
    rows = len(given[0]["present"]) if given else 1
    schemas = inp.get("schemas", {})
    infos, values = {}, {}
    for name in ("body", *MERGE_PARTS):
        if f"{name}_names" not in inp:
            continue
        item = inp.get(name) or {}
        info = keypoints_info(inp[f"{name}_names"], rows, item.get("instance_source", "person"), item.get("geometry", (given[0] if given else {}).get("geometry", "2d")))
        if name in schemas:
            info = dataclasses.replace(info, groups=tuple(dataclasses.replace(group, landmark_schema=schemas[name]) for group in info.groups))
        infos[name], values[name] = info, keypoints_value(inp.get(name), info)
    names, groups = [], []
    for item in inp["layout"]:
        groups.append(Group(item["name"], len(names), len(item["points"]), None))
        names += [f"{item['name']}/{point}" for point in item["points"]]
    layout = PortInfo("keypoints", point_names=tuple(names), groups=tuple(groups))
    regions = {name: tuple(value) for name, value in inp.get("regions", {}).items()}
    params, canonical = MergeParams(**case["params"]), inp.get("canonical")
    outputs, _ = sibling(function, "output_info")("node", params, infos, canonical, layout, regions)
    if executor_stops(function, values):
        return {"keypoints": None}
    plan = sibling(function, "prepare")("node", params, infos, outputs, canonical)
    result = function(params, values, None, node_frame(), plan)[0]["keypoints"]
    return {"keypoints": keypoints_mapping(result, outputs["keypoints"])}


def flag_when_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    """The node `flag_when`: the rows of `value` in the form of node.gate."""
    from skellytracker.core.pipelines.nodes.params import FlagWhenParams
    from skellytracker.core.pipelines.values import InstanceBoxes, PortInfo

    inp = case["input"]
    params, kind, given = FlagWhenParams(**case["params"]), inp["value_type"], inp["value"]
    rows = len(given) if given else 1
    if kind == "keypoints":
        points = max((len(row["xy"]) for row in given or [] if row), default=1)
        info = keypoints_info(inp.get("point_names") or [f"g/p{column}" for column in range(points)], rows)
        value = xy_keypoints([row and row["xy"] for row in given or [None] * rows], [row is not None for row in given or [None] * rows], info,
                             [row and row["score"] for row in given or [None] * rows])
    else:
        info = PortInfo("boxes", max_instances=rows, instance_source="person")
        value = InstanceBoxes.empty(rows)
        for i, row in enumerate(given or []):
            if row is not None:
                value.boxes[i], value.instance_score[i], value.present[i] = [10, 10, 4, 4, 0], row["instance_score"], True
    outputs, _ = sibling(function, "output_info")("node", params, {"value": info})
    assert outputs == {"flag": PortInfo("flag")}
    plan = sibling(function, "prepare")("node", params, {"value": info}, outputs)
    return {"flag": function(params, {"value": value}, None, node_frame(), plan)[0]["flag"]}


def gate_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from skellytracker.core.pipelines.nodes.params import GateParams
    from skellytracker.core.pipelines.values import InstanceBoxes, PortInfo

    instance = ("boxes", "keypoints")

    inp = case["input"]
    value, condition = inp["value"], inp["condition"]
    params = GateParams(**case["params"])
    points = max((len(row["xy"]) for row in (condition if isinstance(condition, list) else []) if row and "xy" in row), default=1)
    infos = {}
    for name, item, other in (("value", value, condition), ("condition", condition, value)):
        kind = inp[f"{name}_type"]
        rows = len(item) if isinstance(item, list) else len(other) if isinstance(other, list) else 1
        if kind == "keypoints":
            infos[name] = keypoints_info(inp.get("point_names") or [f"g/p{column}" for column in range(points)], rows)
        else:
            infos[name] = PortInfo(
                kind, max_instances=rows if kind in instance else None, instance_source="person" if kind in instance else None
            )
    outputs, _ = sibling(function, "output_info")("node", params, infos)
    rows = infos["condition"].max_instances or 0
    if inp["condition_type"] == "keypoints":
        given = condition or [None] * rows
        sent = xy_keypoints(
            [row and row["xy"] for row in given], [row is not None for row in given], infos["condition"],
            [row and row["score"] for row in given],
        )
    elif inp["condition_type"] == "boxes":
        sent = InstanceBoxes.empty(rows)
        for i, row in enumerate(condition or []):
            if row is not None:
                sent.boxes[i], sent.instance_score[i], sent.present[i] = 0.0, row["instance_score"], True
    else:
        sent = condition  # a flag
    values = {"value": boxes_value(value, infos["value"].max_instances), "condition": sent}
    if executor_stops(function, values):
        return {"value": None}
    plan = sibling(function, "prepare")("node", params, infos, outputs)
    result = function(params, values, None, node_frame(), plan)[0]["value"]
    if inp["condition_type"] in instance or result.present.any():
        return {"value": boxes_rows(result)}
    return {"value": None}


def boxes_from_points_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from skellytracker.core.pipelines.nodes.params import BoxesFromPointsParams

    inp = case["input"]
    keypoints = inp["keypoints"]
    params = BoxesFromPointsParams(**case["params"])
    rows = 1 if keypoints is None else len(keypoints["present"])
    infos = {"keypoints": keypoints_info(inp["point_names"], rows)}
    floors = [name for name in ("boxes", "previous_boxes", "reference_boxes") if name in inp]
    infos.update({name: boxes_info(rows) for name in floors})
    outputs, _ = sibling(function, "output_info")("node", params, infos)
    values = {
        "keypoints": infos["keypoints"].empty() if keypoints is None else xy_keypoints(
            keypoints["xy"], keypoints["present"], infos["keypoints"], keypoints["score"],
            **({"instance_score": keypoints["instance_score"]} if "instance_score" in keypoints else {}),
        ),
        **{name: boxes_value(inp[name], rows) for name in floors},
    }
    if "class_index" in inp:
        values["boxes"].class_index[:] = inp["class_index"]
    if executor_stops(function, values):
        return {"boxes": None}
    result = function(params, values, None, node_frame(), sibling(function, "prepare")("node", params, infos, outputs))[0]["boxes"]
    out = {"boxes": boxes_rows(result)}
    if "class_index" in inp:
        out["class_index"] = result.class_index.tolist()
    if "instance_score" in keypoints:
        out["instance_score"] = result.instance_score.tolist()
    return out


def hold_boxes_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from skellytracker.core.pipelines.nodes.params import HoldBoxesParams

    inp = case["input"]
    previous, current, keypoints = inp["previous"], inp["current"], inp.get("previous_keypoints")
    params = HoldBoxesParams(**case["params"])
    rows = len(current or previous or [None])
    infos = {"previous": boxes_info(rows), "current": boxes_info(rows)}
    values = {
        "previous": boxes_value(previous, rows, inp.get("previous_instance_score")),
        "current": boxes_value(current, rows, inp.get("current_instance_score")),
    }
    if keypoints is not None:
        points = max(len(row) for row in keypoints["xy"])
        infos["previous_keypoints"] = keypoints_info([f"g/p{column}" for column in range(points)], rows)
        values["previous_keypoints"] = xy_keypoints(keypoints["xy"], keypoints["present"], infos["previous_keypoints"])
    sibling(function, "output_info")("node", params, infos)
    if executor_stops(function, values):
        return {"boxes": None}
    result = function(params, values, None, node_frame())[0]["boxes"]
    out = {"boxes": boxes_rows(result)}
    if "current_instance_score" in inp:
        out["instance_score"] = result.instance_score.tolist()
    return out


def smooth_boxes_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from skellytracker.core.pipelines.nodes.params import SmoothBoxesParams

    inp = case["input"]
    params = SmoothBoxesParams(**case["params"])
    frames = inp["frames"]
    rows = max(len(frame) for frame in frames if frame is not None)
    stamps = inp.get("timestamps_ms") or [index * 1000.0 / 30.0 for index in range(len(frames))]
    sibling(function, "output_info")("node", params, {"boxes": boxes_info(rows)})
    state, output = None, []
    for index, frame in enumerate(frames):
        context = node_frame(index, stamps[index], inp["running_mode"])
        result, state = function(params, {"boxes": boxes_value(frame, rows)}, state, context)
        output.append(None if frame is None else boxes_rows(result["boxes"]))
    return {"boxes": output}


def smooth_keypoint_scores_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from pydantic import ValidationError

    from skellytracker.core.pipelines.nodes.params import SmoothKeypointScoresParams

    def checked(values: dict[str, Any]) -> Any:
        try:
            return SmoothKeypointScoresParams(**values)
        except ValidationError as error:  # the params model is the check of V-pipeline.graph-7, and its error names no rule
            raise ValueError(f"V-pipeline.graph-7: {error}") from error

    inp = case["input"]
    params, frames = checked(case["params"]), inp["frames"]
    shaped = next(frame for frame in frames if frame is not None and any(row is not None for row in frame))
    info = keypoints_info([f"g/p{column}" for column in range(len(next(row for row in shaped if row is not None)))], len(shaped))
    assert sibling(function, "output_info")("node", params, {"keypoints": info})[0]["keypoints"] == info
    state, output = None, []
    for index, (frame, period) in enumerate(zip(frames, inp.get("set_period_frames") or [None] * len(frames), strict=True)):
        if period is not None:  # `set_params` gives the node new params and keeps its state
            params = checked({"period_frames": period})
        value = info.empty()
        if frame is not None:
            scores = [None if row is None else [point[2] for point in row] for row in frame]
            value = xy_keypoints(frame, [row is not None for row in frame], info, scores)
        if executor_stops(function, {"keypoints": value}):
            output.append(None)
            continue
        result, state = function(params, {"keypoints": value}, state, node_frame(index, index * 1000.0 / 30.0, inp["running_mode"]))
        result = result["keypoints"]
        output.append([result.score[row].tolist() if result.present[row] else None for row in range(len(shaped))])
    return {"scores": output}


def smooth_keypoints_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    import dataclasses

    from skellytracker.core.pipelines.nodes.params import SmoothKeypointsParams

    inp = case["input"]
    params = SmoothKeypointsParams(**case["params"])
    frames, mode, with_rows = inp["frames"], inp["running_mode"], "present" in inp
    row_keys = [key for key in ("instance_score", "track_ids", "side") if key in inp]
    point_keys = [key for key in ("score", "raw_score", "z") if key in inp]
    shaped = next(frame for frame in frames if frame is not None)
    info = keypoints_info([f"g/p{column}" for column in range(len(shaped[0]))], len(shaped), geometry="3d" if "z" in inp else "2d")
    if "z" in inp:
        info = dataclasses.replace(info, depth_units=frozenset(inp.get("depth_units", ["pixel"])))
    ports = {"keypoints": info, **({"boxes": boxes_info(len(shaped))} if "boxes" in inp else {})}
    stamps = inp.get("timestamps_ms") or [index * 1000.0 / inp.get("fps", 30.0) for index in range(len(frames))]
    sibling(function, "output_info")("node", params, ports)
    state = None
    out: dict[str, list[Any]] = {key: [] for key in ("keypoints", *row_keys, *point_keys)}
    for index, frame in enumerate(frames):
        if frame is None:
            value = info.empty()
        else:
            # A row of a case with no `present` is present when it has a valid point.
            valid = [any(not (math.isnan(x) or math.isnan(y)) for x, y in row) for row in frame]
            value = xy_keypoints(frame, inp["present"][index] if with_rows else valid, info)
            for key in (*row_keys, *point_keys):
                getattr(value, key)[:] = inp[key][index]
        boxes = {"boxes": boxes_value(inp["boxes"][index], len(shaped))} if "boxes" in inp else {}
        result, state = function(params, {"keypoints": value, **boxes}, state, node_frame(index, stamps[index], mode))
        ran = not (frame is None and state is None)  # before its first input, the node does not run
        result = result["keypoints"]
        for key, items in out.items():
            items.append(getattr(result, "xy" if key == "keypoints" else key).tolist() if ran else None)
    return out


def associate_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    import dataclasses

    from skellytracker.core.pipelines.nodes.params import AssociateParams

    inp = case["input"]
    params = AssociateParams(**case["params"])
    frames, mode = inp["frames"], inp["running_mode"]
    shaped = next(frame for frame in frames if frame is not None)
    info = keypoints_info([f"hands/p{column}" for column in range(len(shaped["xy"][0]))], len(shaped["present"]), "hands")
    info = dataclasses.replace(info, sided=inp["sided"])
    stamps = inp.get("timestamps_ms") or [index * 1000.0 / inp.get("fps", 30.0) for index in range(len(frames))]
    sibling(function, "output_info")("node", params, {"keypoints": info})
    state = None
    out: dict[str, list[Any]] = {"track_ids": [], "side": []}
    for index, frame in enumerate(frames):
        if frame is None:
            value = info.empty()
        else:
            value = xy_keypoints(frame["xy"], frame["present"], info, frame["score"])
            value.side[:] = frame["side"]
        result, state = function(params, {"keypoints": value}, state, node_frame(index, None if mode == "image" else stamps[index], mode))
        result = result["keypoints"]
        out["track_ids"].append(None if frame is None else result.track_ids.tolist())  # the output of an empty input is empty
        out["side"].append(None if frame is None else result.side.tolist())
    return out


def redetect_trigger_runner(function: Any, case: dict[str, Any]) -> dict[str, Any]:
    from skellytracker.core.pipelines.nodes.params import RedetectTriggerParams

    inp = case["input"]
    params = RedetectTriggerParams(**case["params"])
    frames = inp["frames"]
    connected = any("previous_keypoints" in frame for frame in frames)
    given = [(frame.get("previous_keypoints") or [], frame["previous_boxes"] or []) for frame in frames]
    rows = max([1, *(max(len(keypoints), len(boxes)) for keypoints, boxes in given)])
    points = max([1, *(len(row) for keypoints, _ in given for row in keypoints if row is not None)])
    info = keypoints_info([f"g/p{column}" for column in range(points)], rows)
    infos = {"previous_boxes": boxes_info(rows), **({"previous_keypoints": info} if connected else {})}
    sibling(function, "output_info")("node", params, infos)
    state, triggered = None, []
    for frame, (keypoints, boxes) in zip(frames, given, strict=True):
        values = {"previous_boxes": boxes_value(boxes, rows)}
        if connected:
            values["previous_keypoints"] = xy_keypoints(
                keypoints, [row is not None for row in keypoints], info,
                [row and [point[2] for point in row] for row in keypoints],
            )
        context = node_frame(frame["frame_index"], frame["frame_index"] * 1000.0 / 30.0, inp["running_mode"])
        result, state = function(params, values, state, context)
        triggered.append(result["redetect"])
    return {"triggered": triggered}


# The package functions of each section of the vectors, each with the function that runs it on a case. A runner gives
# None for a case of another function.
RUNNERS: dict[str, tuple[tuple[str, str, Runner], ...]] = {
    "pre.resize.letterbox": (
        (f"{PRE}.resize_letterbox", "letterbox_geometry", letterbox_geometry_runner),
        (f"{PRE}.resize_letterbox", "inverse_points", letterbox_inverse_runner),
    ),
    "pre.resize.fit": (
        (f"{PRE}.resize_fit", "fit", new_fit_runner),
        (f"{PRE}.resize_fit", "inverse_points", fit_inverse_runner),
    ),
    "pre.resize.stretch": (
        (f"{PRE}.resize_stretch", "stretch_geometry", stretch_runner),
        (f"{PRE}.resize_stretch", "inverse_points", stretch_inverse_runner),
    ),
    "pre.resize.affine_crop": (
        (f"{PRE}.resize_affine_crop", "crop_geometry", crop_geometry_runner),
        (f"{PRE}.resize_affine_crop", "unproject", crop_unproject_runner),
        (f"{PRE}.resize_affine_crop", "affine_crop", affine_crop_runner),
    ),
    "pre.resize.interpolation": (
        (f"{PRE}.resize_interpolation", "within_resize_limit", resize_limit_runner),
    ),
    "pre.normalize": (
        (f"{PRE}.normalize", "normalize", normalize_runner),
    ),
    "post.keypoint.decode.simcc": (
        (f"{POST}.keypoint_decode_simcc", "decode_simcc", simcc_runner),
    ),
    "post.keypoint.decode.coordinate": (
        ("skellytracker.core.detectors.keypoint_detectors.onnx_keypoint_detector", "OnnxKeypointDetector", coordinate_decode_runner),
    ),
    "post.keypoint.schema": (
        ("skellytracker.core.detectors.object_detectors.onnx_object_detector", "decode_row_keypoints", packed_row_runner),
        (f"{POST}.keypoint_schema", "crop_instances", crop_instance_runner),
        (f"{POST}.keypoint_schema", "depth_scale", depth_runner),
    ),
    "post.keypoint.score_map": (
        (f"{POST}.keypoint_score_map", "map_scores", score_map_runner),
    ),
    "post.object.selection.nms": (
        (f"{POST}.object_selection_nms", "decode_nms", nms_runner),
    ),
    "post.object.selection.none": (
        (f"{POST}.object_selection_none", "decode_none", none_runner),
    ),
    "post.object.selection.top_k": (
        (f"{POST}.object_selection_top_k", "decode_top_k", top_k_runner),
    ),
    "post.unprojection": (
        (f"{POST}.unprojection", "unproject_points", unproject_points_runner),
        (f"{POST}.unprojection", "unproject_boxes", unproject_boxes_runner),
    ),
    "node.boxes_from_points": (
        (f"{NODES}.boxes.boxes_from_points", "run", boxes_from_points_runner),
    ),
    "node.hold_boxes": (
        LOAD,
        (f"{NODES}.boxes.hold_boxes", "run", hold_boxes_runner),
    ),
    "node.gate": (
        LOAD,
        (f"{NODES}.flow.gate", "run", gate_runner),
    ),
    "node.onnx_model": (
        LOAD,
    ),
    "node.first_of": (
        (f"{NODES}.flow.first_of", "run", first_of_runner),
    ),
    "node.union_boxes": (
        (f"{NODES}.boxes.union_boxes", "run", union_boxes_runner),
    ),
    "node.unique_keypoints": (
        (f"{NODES}.keypoints.unique_keypoints", "run", unique_keypoints_runner),
    ),
    "node.assign_keypoints": (
        (f"{NODES}.keypoints.assign_keypoints", "run", assign_keypoints_runner),
    ),
    "node.associate": (
        (f"{NODES}.keypoints.associate", "run", associate_runner),
    ),
    "node.merge": (
        (f"{NODES}.keypoints.merge", "run", merge_runner),
    ),
    "node.flag_when": (
        (f"{NODES}.flow.flag_when", "run", flag_when_runner),
    ),
    "node.smooth_keypoint_scores": (
        (f"{NODES}.keypoints.smooth_keypoint_scores", "run", smooth_keypoint_scores_runner),
    ),
    "node.smooth_keypoints": (
        (f"{NODES}.keypoints.smooth_keypoints", "run", smooth_keypoints_runner),
    ),
    "node.smooth_boxes": (
        (f"{NODES}.boxes.smooth_boxes", "run", smooth_boxes_runner),
    ),
    "node.redetect_trigger": (
        (f"{NODES}.flow.redetect_trigger", "run", redetect_trigger_runner),
    ),
}


# ---------------------------------------------------------------------------
# The functions that the suites call
# ---------------------------------------------------------------------------


def run_case(section: str, case: dict[str, Any]) -> dict[str, Any]:
    for module, name, runner in RUNNERS.get(section, ()):
        result = runner(package_function(module, name), case)
        if result is not None:
            return result
    raise NotImplementedError(f"no function of the package runs this case of {section}")


def failed_rules(sidecar: dict[str, Any], path: str | None) -> list[str]:
    from skellytracker.core.model_spec.landmark_schemas import (
        load_landmark_schema_registry,
    )
    from skellytracker.core.model_spec.rules import check_sidecar

    failures = check_sidecar(sidecar, relative_path=path, landmark_schemas=load_landmark_schema_registry())
    return [failure.rule for failure in failures]


def resolve_sidecar(path: Path, root: Path) -> dict[str, Any]:
    from skellytracker.core.model_spec import resolve_sidecar_composition

    return resolve_sidecar_composition(path, root)


def load_sidecar(path: Path, root: Path) -> None:
    from skellytracker.core import model_spec

    model_spec.load_sidecar(path, root)


def landmark_schema_folder() -> Path:
    return PACKAGE / "core" / "model_zoo" / "landmark_schemas"


def pipeline_config_schema() -> dict[str, Any]:
    from skellytracker.core.pipelines.config import PipelineConfig

    return PipelineConfig.model_json_schema()


def pipeline_schema_file() -> Path:
    return PACKAGE / "core" / "pipelines" / "pipeline.schema.json"


def pipeline_versions() -> list[str]:
    from skellytracker.core.pipelines.loading import IMPLEMENTED_VERSIONS

    return list(IMPLEMENTED_VERSIONS)
