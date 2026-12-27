"""The one public factory of the `detectors` entry point: from a catalog key to an object that detects.

    detector = create_detector("yolox-person@openmmlab-exporter", execution_provider="cpu")
    detector = create_detector("charuco@skellytracker", board={"squares_x": 7, "squares_y": 5, "square_length_mm": 58.0})
    keypoints = detector.detect(frame)
    detector.close()

`create_detector` uses the `category` of the catalog entry:

- `onnx`: it calls `create_onnx_detector` with the same arguments,
  and it returns its detector.
- `calibration`: it makes the calibration detector with its options. The options are plain values.
  The result has `detect(image)` and `close()`. `detect` takes one BGR or grey `uint8` image and
  returns a `Keypoints` (`names`, `xyz`, `visibility`). The names of charuco are the names
  `CharucoCorner-<i>` of each board corner, in order, then the names `ArucoMarkerCorner-<id>-<j>`.
  A point that is not found has NaN coordinates and the visibility 0.
- `mediapipe`: it raises `DetectorUnavailableError`. The pipeline node `mediapipe_tasks` runs
  MediaPipe.

The options of `charuco@skellytracker`:

- `board`: a `CharucoBoardDefinition`, or a mapping
  of its fields: the keys `squares_x`, `squares_y` and `square_length_mm`, and the optional keys
  `marker_length_ratio` (default 0.8) and `aruco_dictionary_enum` (an OpenCV dictionary number,
  default `cv2.aruco.DICT_4X4_250`). The model checks a mapping. With no `board`, the board is
  the 5x3 board with 54 mm squares. `detector.config.board` is the `CharucoBoardDefinition` of the
  detector.

The options of `aruco@skellytracker`:

- `aruco_ids`: the marker IDs to find, default `(0, 1, 2, 3)`.
- `aruco_dictionary_enum`: an OpenCV dictionary number, default `cv2.aruco.DICT_4X4_50`.

An option with a different name raises `TypeError`. A wrong value raises the Pydantic
`ValidationError`, which names the field. An unknown key raises `DetectorNotFoundError`. An entry
that is not available raises `DetectorUnavailableError` with the reason.

The caller imports no detector class. This module imports each detector module in the body of `create_detector`,
so `import skellytracker.core.detectors` loads no generic detector, no ONNX Runtime and no MediaPipe. The signature of `create_detector` and the
methods `detect(image)` and `close()` stay when the calibration classes change.
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from skellytracker.core.detectors.models.catalog import (
    DetectorUnavailableError,
    get_detector,
    load_detector_sidecar,
    select_entry,
    split_key,
    static_entries,
)
from skellytracker.core.model_spec.model import ObjectDecodeSpec

CALIBRATION_OPTIONS: dict[str, tuple[str, ...]] = {
    "charuco@skellytracker": ("board",),
    "aruco@skellytracker": ("aruco_ids", "aruco_dictionary_enum"),
}


def create_detector(key: str, **options: Any) -> Any:
    """Return the detector of the catalog entry `<key>` or `<key>==<version>`. The module docstring gives the options."""
    static = static_entries()
    if split_key(key)[0] not in {entry.key for entry in static}:
        return create_onnx_detector(key, **options)
    entry = select_entry(key, static)
    if not entry.available:
        raise DetectorUnavailableError(f"{entry.key} is unavailable: {entry.unavailable_reason}")
    if entry.category != "calibration":
        raise DetectorUnavailableError(
            f"{entry.key} is unavailable in `create_detector`: the pipeline node `mediapipe_tasks` runs MediaPipe"
        )
    allowed = CALIBRATION_OPTIONS[entry.key]
    if unknown := sorted(set(options) - set(allowed)):
        raise TypeError(f"{entry.key} takes the options {list(allowed)}; it does not take {unknown}")

    from skellytracker.core.sessions.cpu_session import CpuSession

    if entry.key == "charuco@skellytracker":
        from skellytracker.core.detectors.marker_detectors.charuco.charuco_detector import (
            CharucoDetector,
        )
        from skellytracker.core.detectors.marker_detectors.charuco.charuco_detector_config import (
            CharucoDetectorConfig,
        )

        return CharucoDetector.create(CharucoDetectorConfig(**options), CpuSession())
    from skellytracker.core.detectors.marker_detectors.aruco.aruco_detector import (
        ArucoDetector,
    )
    from skellytracker.core.detectors.marker_detectors.aruco.aruco_detector_config import (
        ArucoDetectorConfig,
    )

    return ArucoDetector.create(ArucoDetectorConfig(**options), CpuSession())


def create_onnx_detector(
    key: str,
    *,
    execution_provider: str,
    size: str | None = None,
    precision: str = "fp32",
    batch: int | None = None,
    ep_options: Mapping[str, str] | None = None,
    device_key: str | None = None,
    object_decode: ObjectDecodeSpec | None = None,
    user_root: Path | str | None = None,
    cpu_threads: int | None = None,
) -> Any:  # `OnnxObjectDetector` or `OnnxKeypointDetector`: a named type would import both here
    """Return the detector of the catalog entry `<key>` or `<key>==<version>`, with its session.

    Implements: format.versioning

    The `role` of the entry selects the detector. The capability check of the catalog refuses a
    sidecar that uses a spec section that the package does not run: `DetectorUnavailableError`
    names the sections. With no `size`, the size is the first size of the sidecar. `batch`,
    `ep_options` and `device_key` are the arguments of `open_session`. `cpu_threads` is the
    intra-op thread count of a session on the CPU EP `cpu`, with the default and the checks of
    `eps.build_session`: with None, half of the physical cores, at least 1. `object_decode` replaces
    `object.decode` of an object detector. A `detect` call raises `VRAMExhaustionError` when the
    session runs out of memory. The detector does not retry the call.
    """
    from skellytracker.core.detectors.keypoint_detectors.onnx_keypoint_detector import (
        OnnxKeypointDetector,
    )
    from skellytracker.core.detectors.models.session import open_session
    from skellytracker.core.detectors.object_detectors.onnx_object_detector import (
        OnnxObjectDetector,
    )

    sidecar = load_detector_sidecar(key, user_root)
    entry = get_detector(key, user_root)
    size = sidecar.default_size if size is None else size
    if entry.role == ("object_detector",):
        make: Any = lambda session: OnnxObjectDetector(sidecar, size, precision, session, object_decode)
    elif entry.role == ("keypoint_detector",):
        make = lambda session: OnnxKeypointDetector(sidecar, size, precision, session)
    else:
        raise DetectorUnavailableError(f"{entry.key} is unavailable: this release has no generic detector for the role {list(entry.role)}")
    make(None)  # the checks of the detector, before the download and the session
    session, _ = open_session(
        entry, sidecar, size, precision,
        execution_provider=execution_provider, batch=batch, ep_options=ep_options, device_key=device_key, cpu_threads=cpu_threads,
    )
    return make(session)
