import unittest

import cv2
import numpy as np
from numpy.typing import NDArray

from skellytracker.core.detectors.keypoint_detectors.charuco import (
    CharucoBoardDefinition,
    CharucoBoardDetection,
    CharucoBoardTracker,
    CharucoDetector,
    CharucoDetectorConfig,
    StandardCharucoBoard,
)
from skellytracker.core.sessions.cpu_session import CpuSession

BLANK = np.full((360, 600), 255, dtype=np.uint8)
LETTER = StandardCharucoBoard.LETTER_5X3.board_definition()


def board_image(board: CharucoBoardDefinition) -> NDArray[np.uint8]:
    return board.cv2_board.generateImage((board.squares_x * 120, board.squares_y * 120), marginSize=30)


def marker_image() -> NDArray[np.uint8]:
    """One marker of the standard boards on a blank image: a marker, and no board that can be named."""
    image = BLANK.copy()
    image[100:220, 100:220] = cv2.aruco.generateImageMarker(LETTER.aruco_dictionary, 0, 120)
    return image


def checked_times(tracker: CharucoBoardTracker, *, frame_ms: float, until_ms: float) -> list[float]:
    """The times of the blank frames that the tracker checked, for frames each `frame_ms` from 0 to `until_ms`."""
    times = [index * frame_ms for index in range(int(until_ms / frame_ms) + 1)]
    return [time for time in times if tracker.process(images={0: BLANK}, timestamp_ms=time) is not None]


class CharucoBoardTrackerSearchTests(unittest.TestCase):
    def test_gaps_grow_by_one_thirtieth_of_a_second_for_each_miss(self) -> None:
        with CharucoBoardTracker(camera_ids=(0,), board=LETTER) as tracker:
            checked = checked_times(tracker, frame_ms=1000 / 30, until_ms=1000)
        self.assertEqual([round(time * 30 / 1000) for time in checked], [0, 1, 3, 6, 10, 15, 21, 28])

    def test_gaps_are_times_and_never_more_than_one_second(self) -> None:
        frame_ms = 5.0  # a 200 fps camera
        with CharucoBoardTracker(camera_ids=(0,), board=LETTER) as tracker:
            checked = checked_times(tracker, frame_ms=frame_ms, until_ms=20_000)
        gaps = np.diff(checked)
        step = 1000 / 30
        for miss, gap in enumerate(gaps[:29], start=1):
            self.assertGreaterEqual(gap, miss * step - 1e-6)
            self.assertLess(gap, miss * step + frame_ms)
        self.assertEqual(set(gaps[30:]), {1000.0})
        self.assertGreater(len(gaps), 33)

    def test_board_in_view_is_detected_on_each_frame_for_one_second_after_it_leaves(self) -> None:
        board = board_image(LETTER)
        with CharucoBoardTracker(camera_ids=(0,), board=LETTER) as tracker:
            for time in range(0, 501, 10):
                self.assertGreater(tracker.process(images={0: board}, timestamp_ms=time)[0].n_valid, 0)
            for time in range(510, 1501, 10):
                self.assertEqual(tracker.process(images={0: BLANK}, timestamp_ms=time)[0].n_valid, 0, time)
            self.assertFalse(tracker.tracking)
            later = [time for time in range(1510, 1700, 10) if tracker.process(images={0: BLANK}, timestamp_ms=time) is not None]
        self.assertEqual(later, [1540, 1610])  # the gaps start again from the shortest one

    def test_board_in_one_camera_keeps_each_camera_detected(self) -> None:
        board = board_image(LETTER)
        with CharucoBoardTracker(camera_ids=("a", "b"), board=LETTER) as tracker:
            for time in range(0, 200, 10):
                result = tracker.process(images={"a": BLANK, "b": board}, timestamp_ms=time)
                self.assertEqual(result["a"].n_valid, 0)
                self.assertGreater(result["b"].n_valid, 0)

    def test_board_that_comes_back_is_found_at_the_next_check(self) -> None:
        board = board_image(LETTER)
        with CharucoBoardTracker(camera_ids=(0,), board=LETTER) as tracker:
            checked_times(tracker, frame_ms=10.0, until_ms=1000)
            found = [time for time in range(1010, 1400, 10) if tracker.process(images={0: board}, timestamp_ms=time) is not None]
        self.assertEqual(found, list(range(found[0], 1400, 10)))  # each frame from the first check
        self.assertEqual(found[0], 1230)  # the checks of the blank frames were at 0, 40, 110, 210, 350, 520, 720 and 960


class CharucoBoardTrackerResultTests(unittest.TestCase):
    def test_points_are_those_of_the_detector(self) -> None:
        for preset in StandardCharucoBoard:
            board = preset.board_definition()
            image = board_image(board)
            expected = CharucoDetector.create(CharucoDetectorConfig(board=board), CpuSession()).detect(image)
            for given in (board, None):
                with self.subTest(preset=preset, given=given), CharucoBoardTracker(camera_ids=(0, 1), board=given) as tracker:
                    result = tracker.process(images={0: image, 1: BLANK}, timestamp_ms=0.0)
                    self.assertEqual(result[0].names, board.all_point_names)
                    np.testing.assert_array_equal(result[0].xyz, expected.xyz)
                    np.testing.assert_array_equal(result[0].visibility, expected.visibility)
                    self.assertEqual(result[1].names, board.all_point_names)
                    self.assertEqual(result[1].n_valid, 0)

    def test_unknown_board_gives_no_result_until_a_standard_board_is_in_view(self) -> None:
        test_board = StandardCharucoBoard.TEST_7X5.board_definition()
        with CharucoBoardTracker(camera_ids=(0,)) as tracker:
            self.assertIsNone(tracker.process(images={0: BLANK}, timestamp_ms=0.0))
            self.assertIsNone(tracker.board)
            checked = [time for time in range(10, 300, 10)
                       if tracker.process(images={0: board_image(test_board)}, timestamp_ms=time) is not None]
            self.assertEqual(tracker.board, test_board)
            self.assertEqual(checked, list(range(40, 300, 10)))  # the first check after the miss at 0 is at 33.3 ms
            # The board type stays for the run: an other standard board gives no corner of its own.
            other = tracker.process(images={0: board_image(LETTER)}, timestamp_ms=300.0)[0]
            self.assertEqual(other.names, test_board.all_point_names)


    def test_unknown_board_checks_each_frame_from_the_first_marker(self) -> None:
        test_board = StandardCharucoBoard.TEST_7X5.board_definition()
        with CharucoBoardTracker(camera_ids=(0, 1)) as tracker:
            self.assertIsNone(tracker.process(images={0: BLANK, 1: BLANK}, timestamp_ms=0))
            # The check at 40 ms sees a marker. With no marker, the next check is 66.7 ms later.
            self.assertIsNone(tracker.process(images={0: BLANK, 1: marker_image()}, timestamp_ms=40))
            self.assertTrue(tracker.tracking)
            self.assertIsNone(tracker.board)
            named = tracker.process(images={0: board_image(test_board), 1: BLANK}, timestamp_ms=50)
            self.assertEqual(tracker.board, test_board)
            self.assertGreater(named[0].n_valid, 0)

    def test_unknown_board_searches_again_one_second_after_the_last_marker(self) -> None:
        with CharucoBoardTracker(camera_ids=(0,)) as tracker:
            tracker.process(images={0: marker_image()}, timestamp_ms=0)
            for time in range(10, 1000, 10):
                tracker.process(images={0: BLANK}, timestamp_ms=time)
                self.assertTrue(tracker.tracking, time)
            tracker.process(images={0: BLANK}, timestamp_ms=1000)
            self.assertFalse(tracker.tracking)


    def test_checks_tells_which_calls_the_tracker_checks(self) -> None:
        with CharucoBoardTracker(camera_ids=(0,), board=LETTER) as tracker:
            told, checked = [], []
            for frame in range(30):
                time = frame * 1000 / 30
                told.append(tracker.checks(time))
                checked.append(tracker.process(images={0: BLANK}, timestamp_ms=time) is not None)
        self.assertEqual(told, checked)
        self.assertEqual([frame for frame, check in enumerate(told) if check], [0, 1, 3, 6, 10, 15, 21, 28])


class CharucoBoardTrackerEveryFrameTests(unittest.TestCase):
    def test_every_frame_checks_each_call_with_no_board_in_view(self) -> None:
        with CharucoBoardTracker(camera_ids=(0,), board=LETTER, detection=CharucoBoardDetection.EVERY_FRAME) as tracker:
            checked = checked_times(tracker, frame_ms=10.0, until_ms=3000)
        self.assertEqual(len(checked), 301)

    def test_every_frame_names_an_unknown_board_on_its_first_frame(self) -> None:
        with CharucoBoardTracker(camera_ids=(0,), detection=CharucoBoardDetection.EVERY_FRAME) as tracker:
            for time in range(0, 500, 10):
                self.assertIsNone(tracker.process(images={0: BLANK}, timestamp_ms=time))
            self.assertGreater(tracker.process(images={0: board_image(LETTER)}, timestamp_ms=500)[0].n_valid, 0)
            self.assertEqual(tracker.board, LETTER)

    def test_the_default_is_in_view(self) -> None:
        with CharucoBoardTracker(camera_ids=(0,)) as tracker:
            self.assertEqual(tracker.detection, CharucoBoardDetection.IN_VIEW)
        self.assertEqual([mode.value for mode in CharucoBoardDetection], ["in_view", "every_frame"])


class CharucoBoardTrackerCallTests(unittest.TestCase):
    def test_start_gives_the_result_of_process_from_a_thread_of_the_tracker(self) -> None:
        image = board_image(LETTER)
        with CharucoBoardTracker(camera_ids=(0,), board=LETTER) as tracker, CharucoBoardTracker(camera_ids=(0,), board=LETTER) as other:
            started = tracker.start(images={0: image}, timestamp_ms=0.0).result()
            np.testing.assert_array_equal(started[0].xyz, other.process(images={0: image}, timestamp_ms=0.0)[0].xyz)
            with self.assertRaisesRegex(ValueError, "must increase"):
                tracker.start(images={0: image}, timestamp_ms=0.0).result()

    def test_time_must_increase(self) -> None:
        with CharucoBoardTracker(camera_ids=(0,), board=LETTER) as tracker:
            tracker.process(images={0: BLANK}, timestamp_ms=10.0)
            with self.assertRaisesRegex(ValueError, "must increase"):
                tracker.process(images={0: BLANK}, timestamp_ms=10.0)

    def test_camera_must_be_one_of_the_tracker(self) -> None:
        with CharucoBoardTracker(camera_ids=(0,), board=LETTER) as tracker, self.assertRaisesRegex(ValueError, "camera"):
            tracker.process(images={1: BLANK}, timestamp_ms=0.0)
