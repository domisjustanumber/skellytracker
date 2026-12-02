# script-purpose: local-study (it made the evidence of one decision entry; no step runs it)
"""Count the tracks of the node `associate` on the public freemocap sample recording, and find why a track starts.

The script runs the `hand` variant of the node `mediapipe_tasks` (`max_instances: 4`, the running
mode `video`) one time on each frame of each camera, and keeps the values. It then runs the node
`associate` on the kept values for each param set of `SETS`, so each set sees the same hands.

It prints three tables:

1. For each camera: the frames by hand count, and the runs of frames with no hand.
2. For each camera, with the defaults: why each new track starts.
   - `no live track`: no track exists (the first hand, or each track ended by `max_age`).
   - `each live track matched`: one more hand than tracks.
   - `a live track is free, cost above the gate`: a track with no match on this frame exists, and
     the match cost of the nearest such track is above `max_match_cost`.
   - `a live track is free, cost in the gate`: the assignment gave the free track to no row.
3. For each param set and camera: the tracks, and the changes of `side` inside a track.

The recording has one person and no ground truth of the hand identity. The skellytracker tests
download it to `~/freemocap_data/recordings/freemocap_test_data/synchronized_videos`. The script
reads the frames in place and writes no file.

Run it in the environment of the skellytracker checkout, from the root of that checkout:

    uv run --no-sync python -B <this file>
"""

from __future__ import annotations

import collections
import pathlib

import cv2
import mediapipe
import numpy as np

from skellytracker.core.pipelines._runtime import mediapipe_tasks, node_associate
from skellytracker.core.pipelines._runtime.context import FrameContext
from skellytracker.core.pipelines.config import AssociateParams, MediapipeTasksParams

SETS = {
    "defaults": {},
    "side_vote_frames 1": {"side_vote_frames": 1},
    "predict_max_gap_ms 0": {"predict_max_gap_ms": 0},
    "keypoint_distance_px 400": {"keypoint_distance_px": 400},
    "keypoint_distance_px 800": {"keypoint_distance_px": 800},
    "max_match_cost 0.95": {"max_match_cost": 0.95},
    "max_match_cost 1.0": {"max_match_cost": 1.0},
    "max_age 30": {"max_age": 30},
    "predict_max_gap_ms 0, keypoint_distance_px 400": {"predict_max_gap_ms": 0, "keypoint_distance_px": 400},
    "max_age 30, predict_max_gap_ms 0, keypoint_distance_px 400": {"max_age": 30, "predict_max_gap_ms": 0, "keypoint_distance_px": 400},
}


def landmarks(video: pathlib.Path) -> tuple[list[tuple[float, object]], tuple[int, int]]:
    """Return `(timestamp_ms, keypoints value)` of each frame of one camera, and the image size."""
    capture = cv2.VideoCapture(str(video))
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    runner = mediapipe_tasks.MediapipeTasksRunner(MediapipeTasksParams(variant="hand", max_instances=4), "video", "hands")
    values, size = [], (0, 0)
    try:
        while True:
            ok, image = capture.read()
            if not ok:
                break
            size = (image.shape[1], image.shape[0])
            t = len(values) * 1000.0 / fps
            values.append((t, runner.run(image, t)))
    finally:
        runner.close()
        capture.release()
    return values, size


def tracks(values: list, size: tuple[int, int], params: AssociateParams) -> tuple[int, int, collections.Counter[str], list[float]]:
    """Run `associate`. Return the track count, the side changes in a track, the reason of each new track, and the costs to a free track."""
    state, sides, why, costs = None, {}, collections.Counter(), []
    for index, (t, value) in enumerate(values):
        before = () if state is None else state.tracks
        out, state = node_associate.run(params, {"keypoints": value}, state, FrameContext(index, t, size[0], size[1], "video"))
        out = out["keypoints"]
        known = {track.id for track in before}
        taken = {int(i) for i in out.track_ids if int(i) in known}
        free = [track for track in before if track.id not in taken]
        for row in np.flatnonzero(out.present):
            track_id = int(out.track_ids[row])
            sides.setdefault(track_id, []).append(int(out.side[row]))
            if track_id in known:
                continue
            if not before:
                why["no live track"] += 1
            elif not free:
                why["each live track matched"] += 1
            else:
                box = node_associate._box(value.xy[row])
                cost = min(node_associate._cost(params, track, t, value.xy[row], value.score[row], box) for track in free)
                costs.append(cost)
                why["a live track is free, cost above the gate" if cost > params.max_match_cost else "a live track is free, cost in the gate"] += 1
    changes = sum(int(np.count_nonzero(np.diff(row_sides))) for row_sides in sides.values())
    return state.next_id, changes, why, costs


def main() -> None:
    folder = pathlib.Path.home() / "freemocap_data" / "recordings" / "freemocap_test_data" / "synchronized_videos"
    stored = {video.stem[-4:]: landmarks(video) for video in sorted(folder.glob("*.mp4"))}
    print("mediapipe", mediapipe.__version__)
    print("\n1. the hands that the landmarker finds")
    for camera, (values, size) in stored.items():
        counts = [int(value.present.sum()) for _, value in values]
        boxes = [node_associate._box(value.xy[row]) for _, value in values for row in np.flatnonzero(value.present)]
        runs, length = [], 0
        for count in counts:
            if count == 0:
                length += 1
            elif length:
                runs.append(length)
                length = 0
        median_box = float(np.median([max(box[2] - box[0], box[3] - box[1]) for box in boxes]))
        print(
            f"{camera}: image {size[0]}x{size[1]}, frames {len(counts)}, frames by hand count {dict(sorted(collections.Counter(counts).items()))}, "
            f"median hand box {median_box:.0f} px, runs with no hand {len(runs)}, longer than 10 frames {sum(run > 10 for run in runs)}, longest {max(runs, default=0)}"
        )
    print("\n2. why a new track starts, with the defaults")
    for camera, (values, size) in stored.items():
        count, _, why, costs = tracks(values, size, AssociateParams())
        cost_text = f", cost to the nearest free track: median {np.median(costs):.2f}, minimum {min(costs):.2f}" if costs else ""
        print(f"{camera}: tracks {count}, {dict(why.most_common())}{cost_text}")
    print("\n3. tracks, and changes of the side inside a track, for each param set")
    for name, changed in SETS.items():
        cells = []
        for camera, (values, size) in stored.items():
            count, changes, _, _ = tracks(values, size, AssociateParams(**changed))
            cells.append(f"{camera} {count} tracks, {changes} side changes")
        print(f"{name}: " + " | ".join(cells))


if __name__ == "__main__":
    main()
