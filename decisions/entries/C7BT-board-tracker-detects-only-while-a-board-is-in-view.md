# C7BT — The board tracker detects only while a board is in view

**Status:** proposed. Items 1 to 6 are decisions of the user of 2026-12-24. Items 7 to 9 are choices of the
implementation, and they wait for the user.

## Context

A calibration board is in view for a short part of a recording, usually at its start. The detection of a board
is a marker search on the CPU. With 3 cameras of 1280x720 it took 8.5 ms for each frame set, in each frame of
the recording, and it ran after the body models. With the pipelines on an RTX 3070 that was about half of the
tracking step. An application decided when to search: FreeMoCap had one rule for recordings and an other rule
for live tracking.

## Decision

1. `CharucoBoardTracker` in `core/detectors/keypoint_detectors/charuco/` decides when a board is detected. An
   application gives it each frame set and decides nothing.
2. It uses OpenCV on the CPU only.
3. While a camera sees the board, it detects in each call, for each camera. After 1 s in which no camera sees
   the board, it searches.
4. While it searches, it checks one call and then waits. The wait grows by 1/30 s for each check with no board,
   to a maximum of 1 s. After a board left, the wait starts again from 1/30 s.
5. Each limit is a time of the frames (`timestamp_ms`). It is not a count of frames, and not the clock of the
   computer.
6. With no board given, the tracker finds a standard board: one marker search, and then each standard board on
   those markers. The first board that it finds stays for the run. This is the logic of `CharucoBoardSelector`,
   as the function `find_standard_board`. The selector stays until no application calls it.
7. A call that the tracker did not check returns None, and so does a call with no known board. A call that it
   checked returns the `Keypoints` of `CharucoDetector` for each camera.
8. The tracker is not a node of a pipeline and not a parameter of `start_pipeline`. `start()` runs a call on a
   thread of the tracker, so that an application can run a pipeline call at the same time.
9. The tracker uses one thread for each camera. It does not set the thread count of OpenCV.

The legacy `Tracker` and its `charuco` stage do not change.

## Reason

- Items 3 and 4: a search costs the same as a detection, so only fewer searches save time. A board that comes
  back into view loses at most 1 s of frames. A board in view at the first frame loses none.
- Item 5: a count of frames means a different time at each frame rate. At 200 fps, 30 frames are 0.15 s. With
  the times of the frames, a recording gives the same result on each computer.
- Item 7: None costs nothing and keeps "not checked" apart from "no board" for the caller. No file format
  changes: both are a frame with no board points.
- Item 8: the run API is in the pipeline spec of skellyspecs (`pipeline.running`), and a new parameter needs a
  change of that spec first. The two calls share no state, so the result of the body does not change.
- Item 9: `cv2.setNumThreads` is one setting for the whole process, so it belongs to the application. Measured
  for 3 cameras: 8.5 ms on 2.6 cores with one OpenCV thread, 8.0 ms on 8 cores with the default of 28.

## Not decided

- A board setting of `start_pipeline`, so that one call returns the body and the board. It needs a spec change.
- The same change for the `calibration_detectors/` folder of the branches that have it.
