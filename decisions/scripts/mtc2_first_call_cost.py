# script-purpose: local-study (it made the evidence of one decision entry; no step runs it)
"""Time the first calls of a pipeline run on JPEG frames, with nobody in view and then with a person.

Evidence of ADR-MTC2. No test runs it. It needs a GPU with the EP pack of the given EP.

    uv run --no-sync python -B decisions/scripts/mtc2_first_call_cost.py [EP] [CAMERAS] [FORM] [WIDTHxHEIGHT]

EP is an EP key (default `trt-rtx`). CAMERAS is the camera count (default 3). FORM is `jpeg` (default)
or `array`. WIDTHxHEIGHT is the frame size: the script resizes the test frames to it (default: the
size of the test frames).

The script starts the built-in pipeline `yolox-rtmw-wholebody@skellytracker` in the running mode
`live`. It sends EMPTY_CALLS calls with a grey frame of the size of the test frames, so the person
detector finds nobody and the keypoint node does not run. Then it sends PERSON_CALLS calls with the
test frames of the package, which show one person. It prints the time of the start, the time of each
call, and the spans of the first call of each part. It writes no file.
"""

import sys
import time

import cv2
import numpy as np

from skellytracker.certification import certify_frames
from skellytracker.core import pipelines
from skellytracker.core.pipelines.timing import duration_ms

PIPELINE = "yolox-rtmw-wholebody@skellytracker"
EMPTY_CALLS, PERSON_CALLS = 6, 8


def main(argv: list[str]) -> int:
    execution_provider = argv[0] if argv else "trt-rtx"
    cameras = int(argv[1]) if len(argv) > 1 else 3
    form = argv[2] if len(argv) > 2 else "jpeg"
    person_jpeg = certify_frames()
    first = cv2.imdecode(np.frombuffer(person_jpeg[0], np.uint8), cv2.IMREAD_COLOR)
    height, width = first.shape[:2]
    if len(argv) > 3:
        width, height = (int(part) for part in argv[3].split("x"))
        resized = []
        for buffer in person_jpeg:
            image = cv2.resize(cv2.imdecode(np.frombuffer(buffer, np.uint8), cv2.IMREAD_COLOR), (width, height))
            resized.append(cv2.imencode(".jpg", image)[1].tobytes())
        person_jpeg = resized
    grey = np.full((height, width, 3), 128, np.uint8)
    ok, grey_jpeg = cv2.imencode(".jpg", grey)
    if not ok:
        raise SystemExit("the grey frame did not encode")

    def frame(index: int) -> object:
        with_person = index >= EMPTY_CALLS
        if form == "jpeg":
            return person_jpeg[(index - EMPTY_CALLS) % len(person_jpeg)] if with_person else grey_jpeg.tobytes()
        return cv2.imdecode(np.frombuffer(person_jpeg[(index - EMPTY_CALLS) % len(person_jpeg)], np.uint8), cv2.IMREAD_COLOR) if with_person else grey

    events: list[dict] = []
    warnings: list[str] = []
    ids = list(range(cameras))
    config = pipelines.load_pipeline(PIPELINE)
    started = time.perf_counter()
    with pipelines.start_pipeline(
        config, camera_ids=ids, running_mode="live", execution_provider=execution_provider,
        timing_sink=events.append, on_warning=lambda warning: warnings.append(f"{warning.code}: {warning.message[:110]}"),
    ) as run:
        print(f"{execution_provider}, {cameras} cameras, {form} frames of {width}x{height}: start {time.perf_counter() - started:.2f} s")
        for index in range(EMPTY_CALLS + PERSON_CALLS):
            seen = len(events)
            begin = time.perf_counter()
            results = run.process_batch({camera: pipelines.Frame(frame(index), frame_index=index, timestamp_ms=index * 33.0) for camera in ids})
            took = (time.perf_counter() - begin) * 1000.0
            ran = sorted(node for node, done in results[ids[0]]["node_ran"].items() if done)
            spans = {f"{event['node_id']}.{event['span']}": round(duration_ms(event), 1) for event in events[seen:] if "span" in event}
            slow = {name: value for name, value in spans.items() if value >= 50.0}
            kind = "person" if index >= EMPTY_CALLS else "empty"
            print(f"call {index:2d} ({kind:6s}): {took:8.1f} ms, nodes that ran {ran}, spans of 50 ms or more {slow}")
    for line in warnings:
        print("warning:", line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
