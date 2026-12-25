"""The board tracker: it detects a ChArUco board only while one is in view.

    with CharucoBoardTracker(camera_ids=(0, 1)) as tracker:       # no board given: it finds a standard board
        points = tracker.process(images={0: image_0, 1: image_1}, timestamp_ms=0.0)
        tracker.board                                             # the board, or None when none was in view yet

`process` gives the `Keypoints` of `CharucoDetector` for each camera of the call, or None for a call
that it did not check. `start` does the same on a thread of the tracker, so that the caller can run
its own work at the same time:

        pending = tracker.start(images=images, timestamp_ms=timestamp_ms)
        ...                                                       # other work of the caller
        points = pending.result()

Beside a call of a pipeline run, `start` changed the pose results of the pipeline from run to run (ADR-C7BT).

- Searching: it checks one call, then waits. The wait grows by 1/30 s for each check that finds no
  marker, to a maximum of 1 s.
- Tracking: from the call in which a camera sees a marker, it checks each call, for each camera.
  After 1 s in which no camera sees a marker, it searches again, from the shortest wait.

With `detection=CharucoBoardDetection.EVERY_FRAME` it checks each call and never waits.

Each limit is a time of the frames (`timestamp_ms`), not a count of calls and not the clock of the
computer. The result of a recording thus does not change with the frame rate or with the speed of
the computer (ADR-C7BT).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from enum import StrEnum
from typing import Any, Self

import numpy as np
from numpy.typing import NDArray

from skellytracker.core.data_primitives import Keypoints
from skellytracker.core.detectors.keypoint_detectors.charuco.charuco_board_definition import (
    CharucoBoardDefinition,
)
from skellytracker.core.detectors.keypoint_detectors.charuco.charuco_board_selection import (
    find_standard_board,
    new_standard_board_detectors,
)
from skellytracker.core.detectors.keypoint_detectors.charuco.charuco_detector import (
    CharucoDetector,
)
from skellytracker.core.detectors.keypoint_detectors.charuco.charuco_detector_config import (
    CharucoDetectorConfig,
)
from skellytracker.core.sessions.cpu_session import CpuSession

CameraId = str | int

SEARCH_WAIT_STEP_MS = 1000 / 30
MAXIMUM_SEARCH_WAIT_MS = 1000.0
BOARD_LOST_AFTER_MS = 1000.0
# A frame at exactly the next check time must not be skipped because of float rounding.
_TIME_TOLERANCE_MS = 1e-6


class CharucoBoardDetection(StrEnum):
    """When the tracker checks a call. The values are those of a recording file (skellyspecs, recording files)."""

    IN_VIEW = "in_view"
    EVERY_FRAME = "every_frame"


class CharucoBoardTracker:
    """One board tracker for the cameras of one run. Call `close()`, or use it in a `with` statement.

    `board` None means a standard board: the first one that a camera sees stays for the run. Until
    then, a marker in view is enough to check each call, so that the board is named on its first
    frame with six corners.
    Use `process` or `start` from one thread at a time, and wait for the result of a `start` before
    the next call. Each camera of a call runs on its own thread. The tracker does not set the thread count of OpenCV, because that count is one setting for the whole
    process: the application sets it (`cv2.setNumThreads`).
    """

    def __init__(
        self, *, camera_ids: Sequence[CameraId], board: CharucoBoardDefinition | None = None,
        detection: CharucoBoardDetection = CharucoBoardDetection.IN_VIEW,
    ) -> None:
        if not camera_ids or len(set(camera_ids)) != len(camera_ids):
            raise ValueError(f"camera_ids must hold one or more unique ids, not {list(camera_ids)!r}")
        self._camera_ids = tuple(camera_ids)
        self._detection = detection
        self._threads = ThreadPoolExecutor(max_workers=len(self._camera_ids), thread_name_prefix="charuco-board")
        # One thread, so that the calls of `start` stay serial and in their order.
        self._call_thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="charuco-board-call")
        self._board: CharucoBoardDefinition | None = None
        self._detectors: dict[CameraId, CharucoDetector] = {}
        # An OpenCV detector is not known to be safe for two threads, so each camera has its own.
        self._standard_boards = {camera: new_standard_board_detectors() for camera in self._camera_ids} if board is None else {}
        if board is not None:
            self._use(board)
        self._tracking = False
        self._misses = 0
        self._next_check_ms = float("-inf")
        self._last_seen_ms = float("-inf")
        self._last_ms = float("-inf")

    @property
    def board(self) -> CharucoBoardDefinition | None:
        """The board of the run. None until a camera sees a standard board."""
        return self._board

    @property
    def detection(self) -> CharucoBoardDetection:
        return self._detection

    @property
    def tracking(self) -> bool:
        """True while a marker was in view in the last second."""
        return self._tracking

    def process(self, *, images: Mapping[CameraId, NDArray[np.uint8]], timestamp_ms: int | float) -> dict[CameraId, Keypoints] | None:
        """Check the images of one moment, when a check is due. Return the points of each camera, or None with no check.

        A call with no known board also returns None. `timestamp_ms` must increase from call to call.
        """
        unknown = [camera for camera in images if camera not in self._camera_ids]
        if not images or unknown:
            raise ValueError(f"a call needs an image of one or more of the cameras {list(self._camera_ids)!r}, not of {unknown!r}")
        if timestamp_ms <= self._last_ms:
            raise ValueError(f"timestamp_ms must increase: got {timestamp_ms} after {self._last_ms}")
        self._last_ms = timestamp_ms
        if not self.checks(timestamp_ms):
            return None
        if self._board is None:
            found = self._for_each_camera(images, lambda camera, image: find_standard_board(image, *self._standard_boards[camera]))
            preset = next((preset for preset, _ in found.values() if preset is not None), None)
            if preset is None:
                self._saw_marker(any(marker for _, marker in found.values()), timestamp_ms)
                return None
            self._use(preset.board_definition())
        points = self._for_each_camera(images, lambda camera, image: self._detectors[camera].detect(image))
        self._saw_marker(any(camera_points.n_valid for camera_points in points.values()), timestamp_ms)
        return points

    def checks(self, timestamp_ms: int | float) -> bool:
        """True when `process` checks a call at this time. A caller that reads frames from a file can skip the others."""
        return (self._detection is CharucoBoardDetection.EVERY_FRAME or self._tracking
                or timestamp_ms >= self._next_check_ms - _TIME_TOLERANCE_MS)

    def start(self, *, images: Mapping[CameraId, NDArray[np.uint8]], timestamp_ms: int | float) -> Future[dict[CameraId, Keypoints] | None]:
        """Run `process` on a thread of the tracker. `result()` gives its result, or raises its error."""
        return self._call_thread.submit(self.process, images=images, timestamp_ms=timestamp_ms)

    def close(self) -> None:
        self._call_thread.shutdown()
        self._threads.shutdown()

    def _use(self, board: CharucoBoardDefinition) -> None:
        self._board = board
        self._detectors = {camera: CharucoDetector.create(CharucoDetectorConfig(board=board), CpuSession()) for camera in self._camera_ids}
        self._standard_boards = {}

    def _saw_marker(self, seen: bool, timestamp_ms: int | float) -> None:
        """Take the result of one check: stay with each call, or wait longer for the next check."""
        if seen:
            self._tracking, self._misses, self._last_seen_ms = True, 0, timestamp_ms
        elif not self._tracking or timestamp_ms - self._last_seen_ms >= BOARD_LOST_AFTER_MS - _TIME_TOLERANCE_MS:
            self._tracking = False
            self._misses += 1
            self._next_check_ms = timestamp_ms + min(self._misses * SEARCH_WAIT_STEP_MS, MAXIMUM_SEARCH_WAIT_MS)

    def _for_each_camera(self, images: Mapping[CameraId, NDArray[np.uint8]], work: Callable[[CameraId, NDArray[np.uint8]], Any]) -> dict[CameraId, Any]:
        started = {camera: self._threads.submit(work, camera, image) for camera, image in images.items()}
        return {camera: result.result() for camera, result in started.items()}

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
