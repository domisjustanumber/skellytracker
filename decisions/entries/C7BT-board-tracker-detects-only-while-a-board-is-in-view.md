# C7BT — The board tracker detects only while a board is in view

**Status:** accepted, 2026-12-24 (user).

## Context

A calibration board is in view for a short part of a recording, usually at its start. The detection of a board
is a marker search on the CPU. With 3 cameras of 1280x720 it took 8.5 ms for each frame set, in each frame of
the recording, and it ran after the body models. With the pipelines on an RTX 3070 that was about half of the
tracking step. An application decided when to search: FreeMoCap had one rule for recordings and an other rule
for live tracking.

## Decision

1. `CharucoBoardTracker` in `core/detectors/keypoint_detectors/charuco/` decides when a board is detected. An
   application gives it each frame set and decides nothing.
2. It uses OpenCV on the CPU only. It is not a node of a pipeline and not a parameter of `start_pipeline`: the
   pipeline spec does not change. `start()` runs a call on a thread of the tracker, so that an application can
   run a pipeline call at the same time.
3. While a camera sees a marker or a corner of the board, it detects in each call, for each camera. After 1 s
   in which no camera sees one, it searches.
4. While it searches, it checks one call and then waits. The wait grows by 1/30 s for each check with no
   marker, to a maximum of 1 s. After a board left, the wait starts again from 1/30 s.
5. Each limit is a time of the frames (`timestamp_ms`). It is not a count of frames, and not the clock of the
   computer.
6. With no board given, the tracker finds a standard board: one marker search, and then each standard board on
   those markers (`find_standard_board`). The first board that it finds stays for the run. Until it finds one,
   a marker in view is enough to check each call. There is no limit for a marker that never becomes a board.
7. `detection` is `in_view` (items 3 and 4, the default) or `every_frame`: the tracker then checks each call.
8. A call that the tracker did not check returns None, and so does a call with no known board. A call that it
   checked returns the `Keypoints` of `CharucoDetector` for each camera.
9. The tracker uses one thread for each camera. Nothing sets the thread count of OpenCV.
10. `CharucoBoardSelector` stays until the legacy tracker path of FreeMoCap goes. The legacy `Tracker` and its
    `charuco` stage do not change.

## Reason

- Items 3 and 4: a search costs the same as a detection, so only fewer searches save time. A board that comes
  back into view loses at most 1 s of frames. A board in view at the first frame loses none.
- Item 3: one marker only sets how often the tracker checks. It does not say that a frame is usable for a
  calibration. A false marker costs at most 1 s of detection.
- Item 5: a count of frames means a different time at each frame rate. At 200 fps, 30 frames are 0.15 s. With
  the times of the frames, a recording gives the same result on each computer.
- Item 6: the board type needs six corners in one camera. With waits between the checks, a recording lost 12
  frame sets where the board came into view, and 3 with the board given.
- Item 7: a user can fill in the frames that a run did not check, with a new run.
- Item 8: None keeps "not checked" apart from "no board". A recording file keeps them apart too (skellyspecs,
  recording files).
- Item 2, `start()`: FreeMoCap measured that the pose results of a pipeline changed from run to run while a call of
  `start()` ran at the same time as the pipeline call. The cause is not known. FreeMoCap calls `process()` before the
  pipeline call (FreeMoCap ADR-DSB2).
- Item 9: `cv2.setNumThreads` is one setting for the whole process, so it belongs to the application. Measured
  for 3 cameras: 8.0 ms on 8 cores with the OpenCV default of 28 threads, 8.5 ms on 2.6 cores with one.

## Not decided

- The same change for the `calibration_detectors/` folder of the branches that have it. It comes after the
  work for the recordings of FreeMoCap.
