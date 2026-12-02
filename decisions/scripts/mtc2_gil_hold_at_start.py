# script-purpose: local-study (it made the evidence of one decision entry; no step runs it)
"""Measure how long the start of a pipeline run in a worker thread stops the main thread.

Evidence of ADR-MTC2. No test runs it. It needs a GPU with the EP pack of the given EP.

    uv run --no-sync python -B decisions/scripts/mtc2_gil_hold_at_start.py [EP] [CAMERAS]

EP is an EP key or `auto` (default `auto`). CAMERAS is the camera count (default 3).

The main thread runs a loop that sleeps 1 ms and records the time of each pass. A pass that takes
much longer than 1 ms shows that the main thread did not get the interpreter lock (the GIL). A
worker thread does the steps of a start, one after the other: the import of the package, the choice
of the EP with `eps.recommend("performance")` for `auto`, `load_pipeline`, `start_pipeline`, and one call on JPEG
frames. For each step the script prints its time, and the longest gaps of the main thread inside it.
It writes no file.
"""

import sys
import threading
import time

GAP_MS = 50.0  # a pass of the main loop that is longer than this is a gap


def main(argv: list[str]) -> int:
    requested = argv[0] if argv else "auto"
    cameras = int(argv[1]) if len(argv) > 1 else 3
    ticks: list[float] = []
    steps: list[tuple[str, float, float]] = []
    done = threading.Event()

    def worker() -> None:
        def step(name: str, call):  # noqa: ANN001, ANN202 - a local helper of a one-off script
            begin = time.perf_counter()
            value = call()
            steps.append((name, begin, time.perf_counter()))
            return value

        def imports():  # noqa: ANN202
            from skellytracker.certification import certify_frames
            from skellytracker.core import eps, pipelines
            return certify_frames, eps, pipelines

        certify_frames, eps, pipelines = step("import skellytracker", imports)
        chosen = requested
        if requested == "auto":
            chosen = step("eps.recommend(\"performance\")", lambda: eps.recommend("performance")).chosen.ep_key
        config = step("load_pipeline", lambda: pipelines.load_pipeline("yolox-rtmw-wholebody@skellytracker"))
        ids = list(range(cameras))
        run = step(f"start_pipeline ({chosen})", lambda: pipelines.start_pipeline(
            config, camera_ids=ids, running_mode="live", execution_provider=chosen))
        frames = step("certify_frames()", certify_frames)
        for index in range(3):
            step(f"process_batch {index}", lambda index=index: run.process_batch(
                {camera: pipelines.Frame(frames[index], frame_index=index, timestamp_ms=index * 33.0) for camera in ids}))
        step("close", run.close)
        done.set()

    thread = threading.Thread(target=worker, name="start")
    thread.start()
    while not done.is_set() and thread.is_alive():
        ticks.append(time.perf_counter())
        time.sleep(0.001)
    thread.join()
    gaps = [(ticks[i], (ticks[i + 1] - ticks[i]) * 1000.0) for i in range(len(ticks) - 1) if (ticks[i + 1] - ticks[i]) * 1000.0 >= GAP_MS]
    print(f"requested {requested}, {cameras} cameras; a gap is a pass of the main loop of {GAP_MS:.0f} ms or more")
    for name, begin, end in steps:
        inside = sorted((round(length) for at, length in gaps if begin - 0.001 <= at <= end), reverse=True)
        print(f"{name:32s} {(end - begin) * 1000.0:8.0f} ms; main thread stopped for {sum(inside):5d} ms in {len(inside)} gaps; longest {inside[:4]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
