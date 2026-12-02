"""Shared helpers of the DML trial. Helpers copied from skellytracker/tests/processing/test_preprocess_graph.py (dom/native-jpeg).

Evidence of ADR-C75N, for the DirectML trial of 2026-11-18 that ADR-W4NW cites. The check scripts of this folder
import it; run them with run.sh. A cleanup on 2026-12-02 replaced the local path of the main checkout with a path
relative to this file (the root of this repository). The logic did not change. No test runs it.
Layout of a run: this folder holds the scripts; ../src/ is a copy of the package source of the branch dom/native-jpeg
of 2026-11-18 (the sidecars of EXPORT_ZOO); ../results/ gets the JSON output. Do not commit src/ or results/.
The model files are read in place from the model zoo of the main checkout; on 2026-11-18 it held the files of that date.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort

from skellytracker.core.model_spec.model import SidecarModel
from skellytracker.core.model_spec.loader import load_sidecar
from skellytracker.tests.model_spec import sidecars

TRIAL = Path(__file__).resolve().parents[1]
RESULTS = TRIAL / "results"
MAIN = Path(__file__).resolve().parents[4]  # the root of this repository
ZOO_MODELS = MAIN / "skellytracker" / "core" / "model_zoo" / "detectors"  # read in place only
EXPORT_ZOO = TRIAL / "src" / "skellytracker" / "core" / "model_zoo"
DML_DEVICE = 0  # DxgiAdapterNumber 0 = RTX 3070 (get_ep_devices); 1 = Intel UHD 770; 2 = 3070 again (a virtual display path)
DML = "DmlExecutionProvider"
CPU = "CPUExecutionProvider"

# --- copied from the test ---
SIZES = {"affine_crop": "m"}
BASES = {"affine_crop": sidecars.simcc_keypoint_detector, "none": sidecars.packed_pose_detector}


def sidecar_of(method: str, interpolation: Any, compute: Any, normalization: Any = "none", color: str = "bgr", **changes: Any) -> SidecarModel:
    size = SIZES.get(method, "n")
    resize: dict[str, Any] = {"method": method, "interpolation": interpolation, "compute_dtype": compute}
    if method == "letterbox":
        resize |= ({"pad_position": "center", "rounding": "half_up", "pad_value": [10, 128, 240]} if color == "bgr"
                   else {"pad_position": "top_left", "rounding": "half_even", "pad_value": 114})
    elif method == "fit":
        resize["pad_value"] = [10, 128, 240] if color == "bgr" else 114
    elif method == "affine_crop":
        resize["crop_policy"] = ({"expand_ratio": 1.25, "maintain_aspect_ratio": True, "pad_value": [10, 128, 240]} if color == "bgr"
                                 else {"expand_ratio": 1.0, "maintain_aspect_ratio": False, "pad_value": 114})
    data = {"input.normalization": normalization, "input.color_format": color, "input.dtype": {"fp32": "float32", "fp16": "float16"},
            f"sizes.{size}.onnx.precision_artifacts.fp16": {"filename": f"demo-{size}-fp16.onnx", "sha256": sidecars.SHA}}
    if method != "none":
        data["input.resize"] = resize
    return SidecarModel.model_validate(sidecars.changed(BASES.get(method, sidecars.nms_detector)(), data | changes))


def rois_of(src_w: int, src_h: int) -> list[tuple[float, ...]]:
    return [
        (0.5 * src_w, 0.5 * src_h, 0.4 * src_w, 0.5 * src_h, 0.0),
        (0.9 * src_w, 0.1 * src_h, 0.5 * src_w, 0.6 * src_h, 0.0),
        (0.3 * src_w, 0.6 * src_h, 0.3 * src_w, 0.3 * src_h, 0.4),
    ]
# --- end of the copy ---


def far_corner_rois(src_w: int, src_h: int) -> list[tuple[float, ...]]:
    """ROIs at the far (bottom-right) corner: float precision stress of the sampler positions."""
    return [
        (0.97 * src_w, 0.96 * src_h, 0.05 * src_w, 0.08 * src_h, 0.0),
        (src_w - 40.0, src_h - 60.0, 60.0, 90.0, 0.0),
        (0.95 * src_w, 0.93 * src_h, 0.08 * src_w, 0.1 * src_h, 0.3),
    ]


def shipped(name: str) -> SidecarModel:
    path = {"yolox": EXPORT_ZOO / "detectors/object_detectors/yolox-person/yolox-person.yaml",
            "rtmw": EXPORT_ZOO / "detectors/keypoint_detectors/rtmw/wholebody133/rtmw-wholebody133.yaml"}[name]
    return load_sidecar(path, EXPORT_ZOO)


_GRADIENTS: dict[tuple[int, int], np.ndarray] = {}


def synth(w: int, h: int, seed: int) -> np.ndarray:
    """Synthetic BGR uint8 frame: a gradient (0-127) plus uniform noise (0-127). No camera data."""
    if (w, h) not in _GRADIENTS:
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        g = np.stack([x / max(w - 1, 1), y / max(h - 1, 1), (x + y) / max(w + h - 2, 1)], -1) * 127
        _GRADIENTS[(w, h)] = g.astype(np.uint8)
    return _GRADIENTS[(w, h)] + np.random.default_rng(seed).integers(0, 128, (h, w, 3), dtype=np.uint8)


def session(model: bytes | str, ep: str, *, mem_pattern_off: bool = True, sequential: bool = True,
            profile_prefix: str | None = None, device_id: int = DML_DEVICE, strict: bool = False) -> ort.InferenceSession:
    """Mirror of open_session (log level 3, ORT_ENABLE_ALL, assignment info) with the DML settings."""
    so = ort.SessionOptions()
    so.log_severity_level = 3
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.add_session_config_entry("session.record_ep_graph_assignment_info", "1")
    if strict:
        so.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
    if ep == DML:
        if mem_pattern_off:
            so.enable_mem_pattern = False
        if sequential:
            so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        providers = [(DML, {"device_id": device_id}), CPU]
    else:
        providers = [CPU]
    if profile_prefix:
        so.enable_profiling = True
        so.profile_file_prefix = profile_prefix
    return ort.InferenceSession(model, sess_options=so, providers=providers)


def assignment(sess) -> dict:
    counts: dict[str, int] = {}
    cpu_ops: dict[str, int] = {}
    for sub in sess.get_provider_graph_assignment_info():
        nodes = list(sub.get_nodes())
        counts[sub.ep_name] = counts.get(sub.ep_name, 0) + len(nodes)
        if sub.ep_name == CPU:
            for n in nodes:
                cpu_ops[n.op_type] = cpu_ops.get(n.op_type, 0) + 1
    return {"nodes_by_ep": counts, "cpu_op_types": cpu_ops}


def profile_providers(path: str) -> dict:
    """Node count per provider of the kernel events of one profile JSON (first run only)."""
    events = json.loads(Path(path).read_text())
    per: dict[str, set] = {}
    for e in events:
        args = e.get("args", {})
        if e.get("cat") == "Node" and "provider" in args and e.get("name", "").endswith("_kernel_time"):
            per.setdefault(args["provider"], set()).add((e["name"].rsplit("_kernel_time", 1)[0], args.get("op_name")))
    return {p: {"nodes": len(v), "op_types": sorted({op for _, op in v})} for p, v in per.items()}


def dump(name: str, data: Any) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / name).write_text(json.dumps(data, indent=1, default=str))
