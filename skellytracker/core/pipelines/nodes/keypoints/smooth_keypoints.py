"""The node ``smooth_keypoints``: a one-euro or a Kalman filter on the points of each instance row.

Implements: node.smooth_keypoints
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from skellytracker.core.pipelines._runtime.context import (
    TIMESTAMP_RULE,
    FrameContext,
    TimestampOrderError,
)
from skellytracker.core.pipelines.nodes.params import (
    KalmanKeypointFilter,
    OneEuroKeypointFilter,
    SmoothKeypointsParams,
)
from skellytracker.core.pipelines.values import (
    InstanceBoxes,
    InstanceKeypoints,
    PortInfo,
)

# After its first input, an empty input is a miss for the gap hold and the reset (Behaviour step 2).
READS_EMPTY: frozenset[str] = frozenset({"keypoints"})
# The initial velocity variance of the Kalman filter, in (px/s)²: 10 (px/frame)² at 30 fps.
INITIAL_VELOCITY_VARIANCE = 9000.0
# With the speed unit `box`, a row with a smaller box size has no box size (Behaviour step 7).
MIN_BOX_SIZE = 1e-6


@dataclass(frozen=True)
class SmoothKeypointsState:
    """The state of one camera. ``run`` makes a new state at each call and changes no array in place.

    ``A`` is the number of axes of the filter: 2 for x and y, or 3 with ``filter_z``, where the third axis is z.
    """

    last_t: float
    """The ``timestamp_ms`` of the last frame that the node ran on."""
    has_state: NDArray[np.bool_]
    """``(I,)``: false for a row whose state is empty."""
    est: NDArray[np.float64]
    """``(I, P, A)``: the estimate of each axis. NaN for an axis with no estimate."""
    d: NDArray[np.float64]
    """``(I, P, A)``: the one-euro derivative, in pixels per second, or in box sizes per second with the speed unit ``box``."""
    v: NDArray[np.float64]
    """``(I, P, A)``: the Kalman velocity, in pixels per second."""
    cov: NDArray[np.float64]
    """``(I, P, A, 4)``: the Kalman covariance of each axis, as ``cov00, cov01, cov10, cov11``."""
    t_detected: NDArray[np.float64]
    """``(I, P)``: the time of the last detection of each point. NaN when empty."""
    input_detected: NDArray[np.float64]
    """``(I, P, A)``: the input of each axis at its last detection, before the filter. NaN when empty. The z of a detection with no z stays that of the detection before."""
    t_valid: NDArray[np.float64]
    """``(I,)``: the time of the last frame on which the input row had a valid point."""
    last_score: NDArray[np.float64]
    """``(I,)``: the ``instance_score`` of the last present input row. 0 when the row was never present."""
    last_track: NDArray[np.int64]
    """``(I,)``: the ``track_ids`` value of the last present input row. -1 when the row was never present."""
    last_side: NDArray[np.int64]
    """``(I,)``: the ``side`` of the last present input row. -1 when the row was never present."""


def output_info(
    node_id: str, params: SmoothKeypointsParams, inputs: dict[str, PortInfo]
) -> tuple[dict[str, PortInfo], list[dict[str, Any]]]:
    """Check the load rules that need the ports, and return the facts of the output ``keypoints``: those of the input.

    Implements: node.smooth_keypoints

    It checks V-node.smooth_keypoints-4, -5 and -6.
    """
    keypoints, boxes = inputs["keypoints"], inputs.get("boxes")
    # The method `kalman` has no `speed_unit`, so it takes no `boxes` input.
    if (boxes is not None) != (getattr(params.filter, "speed_unit", "px") == "box"):
        raise ValueError(f"V-node.smooth_keypoints-4: {node_id}: the input boxes and the speed unit box need each other")
    if boxes is not None and (boxes.instance_source, boxes.max_instances) != (keypoints.instance_source, keypoints.max_instances):
        raise ValueError(f"V-node.smooth_keypoints-5: {node_id}: boxes does not have the instance source and the rows of keypoints")
    # `beta`, the noise params of `kalman` and the box size are in pixels: they do not fit a z in another unit.
    if params.filter_z and not (keypoints.geometry == "3d" and keypoints.depth_units == {"pixel"}):
        raise ValueError(f"V-node.smooth_keypoints-6: {node_id}: filter_z needs a 3d input with the depth unit pixel in each group")
    return {"keypoints": keypoints}, []


def _initial_cov(params: SmoothKeypointsParams, shape: tuple[int, ...]) -> NDArray[np.float64]:
    """Return cov_init = diag(10 measurement_noise, 9000) for each axis of each point (step 5). Only ``kalman`` uses it."""
    cov = np.zeros((*shape, 4))
    if params.filter.method != "kalman":
        return cov
    cov[..., 0] = params.filter.measurement_noise * 10.0
    cov[..., 3] = INITIAL_VELOCITY_VARIANCE
    return cov


def _one_euro(
    params: SmoothKeypointsParams, state: SmoothKeypointsState, z: Any, dt: float, measured: Any, has: Any, hold: Any, size: Any,
) -> tuple[Any, ...]:
    """Return ``(output, est, d, v, cov)`` after the method ``one_euro`` (step 7).

    ``measured`` and ``has`` tell which axes have a measurement and an estimate: ``(I, P, 1)`` or ``(I, P, A)``. ``hold``
    is ``(I, P, 1)``. ``size`` is None for the speed unit ``px``. For ``box`` it is ``(I, 1, 1)``: the box size of each
    row, and NaN for a row with no box size.
    """
    given: OneEuroKeypointFilter = params.filter
    a_d = 1.0 / (1.0 + 1.0 / (2.0 * math.pi * given.d_cutoff * dt))
    previous = state.input_detected if given.derivative_from == "input" else state.est
    d = a_d * (z - previous) / (dt if size is None else size * dt) + (1.0 - a_d) * state.d
    a = 1.0 / (1.0 + 1.0 / (2.0 * math.pi * (given.min_cutoff + given.beta * np.abs(d)) * dt))
    update = measured & has
    est = np.where(update, a * z + (1.0 - a) * state.est, np.where(measured, z, np.where(hold, state.est, np.nan)))
    d = np.where(update, d, state.d)
    if size is None:
        return est, est, d, state.v, state.cov
    # A row with no box size has no speed: the output is the input, and the estimate and the derivative wait for the next box.
    skip = update & np.isnan(size)
    return np.where(skip, z, est), np.where(skip, state.est, est), np.where(skip, state.d, d), state.v, state.cov


def _kalman(params: SmoothKeypointsParams, state: SmoothKeypointsState, z: Any, dt: float, measured: Any, has: Any, hold: Any) -> tuple[Any, ...]:
    """Return ``(output, est, d, v, cov)`` after the method ``kalman`` (step 8). The masks are those of ``_one_euro``."""
    given: KalmanKeypointFilter = params.filter
    c00, c01, c10, c11 = (state.cov[..., index] for index in range(4))
    p01 = c01 + dt * c11
    p00 = c00 + dt * c10 + dt * p01 + given.process_noise_pos * dt
    p11 = c11 + given.process_noise_vel * dt
    p10 = c10 + dt * c11
    predicted = state.est + state.v * dt
    s = p00 + given.measurement_noise
    g0, g1 = p00 / s, p10 / s
    innovation = z - predicted
    est = np.where(
        has,
        np.where(measured, predicted + g0 * innovation, np.where(hold, predicted, np.nan)),
        np.where(measured, z, np.nan),
    )
    v = np.where(has, np.where(measured, state.v + g1 * innovation, np.where(hold, state.v, 0.0)), 0.0)
    updated = np.stack([(1.0 - g0) * p00, (1.0 - g0) * p01, p10 - g1 * p00, p11 - g1 * p01], axis=-1)
    cov = np.where(
        has[..., None],
        np.where(measured[..., None], updated, np.stack([p00, p01, p10, p11], axis=-1)),
        _initial_cov(params, state.est.shape),
    )
    return est, est, state.d, v, cov


def run(
    params: SmoothKeypointsParams, inputs: dict[str, Any], state: SmoothKeypointsState | None, frame: FrameContext, infos: Any = None
) -> tuple[dict[str, InstanceKeypoints], SmoothKeypointsState | None]:
    """Filter the points of one frame. Return the output and the new state.

    Implements: node.smooth_keypoints

    The function refuses a ``timestamp_ms`` that does not increase with a ``TimestampOrderError`` that
    starts with ``V-node.smooth_keypoints-3``.
    """
    keypoints: InstanceKeypoints = inputs["keypoints"]
    if frame.running_mode == "image":
        return {"keypoints": keypoints}, None
    if state is None and not keypoints.present.any():
        return {"keypoints": keypoints}, None  # before the first input that is not empty (step 2)
    t = frame.timestamp_ms
    if t is None:
        raise ValueError("the node smooth_keypoints needs the timestamp_ms of the frame")
    if state is not None and not t > state.last_t:
        raise TimestampOrderError(f"{TIMESTAMP_RULE}: timestamp_ms must increase from frame to frame")
    rows, points = keypoints.score.shape
    axes = 3 if params.filter_z else 2
    if state is None:
        state = SmoothKeypointsState(
            last_t=math.nan, has_state=np.zeros(rows, dtype=bool), est=np.full((rows, points, axes), np.nan),
            d=np.zeros((rows, points, axes)), v=np.zeros((rows, points, axes)), cov=_initial_cov(params, (rows, points, axes)),
            t_detected=np.full((rows, points), np.nan), input_detected=np.full((rows, points, axes), np.nan), t_valid=np.full(rows, np.nan),
            last_score=np.zeros(rows), last_track=np.full(rows, -1, dtype=np.int64),
            last_side=np.full(rows, -1, dtype=np.int64),
        )
    dt = (t - state.last_t) / 1000.0
    # A row that is not present has only missing points. `z` is the measurement of each axis, as in the spec: with `filter_z`, the depth is its third axis.
    z = np.where(keypoints.present[:, None, None], np.dstack([keypoints.xy, keypoints.z]) if params.filter_z else keypoints.xy, np.nan)
    valid = ~np.isnan(z[..., :2]).any(axis=2)
    with np.errstate(invalid="ignore", divide="ignore"):
        # Step 6: the rows with a state.
        has_est = ~np.isnan(state.est[..., 0])
        detected = valid
        if params.max_velocity is not None:
            # Not from the estimate: it is behind a point that moves (skellyspecs ADR-C8W9).
            distance = np.sqrt(((z[..., :2] - state.input_detected[..., :2]) ** 2).sum(axis=2))
            near = distance <= params.max_velocity * (t - state.t_detected) / 1000.0
            detected = np.where(valid & has_est, near, valid)
        t_detected = np.where(detected, t, state.t_detected)
        hold = ~detected & has_est & (params.max_gap_ms is not None) & (t - t_detected <= (params.max_gap_ms or 0.0))
        measured, has = detected[..., None], has_est[..., None]
        if params.filter_z:
            # x and y have a measurement and an estimate together. The z axis has its own: a detected point can have no z (step 6.6).
            measured = measured & ~np.isnan(z)
            has = np.concatenate([has, has, ~np.isnan(state.est[..., 2:])], axis=2)
        input_detected = np.where(measured, z, state.input_detected)
        if params.filter.method == "one_euro":
            size = None
            if params.filter.speed_unit == "box":
                boxes: InstanceBoxes = inputs["boxes"]
                size = (boxes.boxes[:, 2] + boxes.boxes[:, 3]) / 2.0
                size = np.where(boxes.present & (size >= MIN_BOX_SIZE), size, np.nan)[:, None, None]
            output, est, d, v, cov = _one_euro(params, state, z, dt, measured, has, hold[..., None], size)
        else:
            output, est, d, v, cov = _kalman(params, state, z, dt, measured, has, hold[..., None])
    # Step 5: the first frame of a row. The output is the input.
    new = ~state.has_state
    first = new[:, None, None]
    xy = np.where(first, z, output)[..., :2]
    est = np.where(first, np.where(valid[..., None], z, np.nan), est)
    d = np.where(first, 0.0, d)
    v = np.where(first, 0.0, v)
    cov = np.where(first[..., None], _initial_cov(params, est.shape), cov)
    t_detected = np.where(new[:, None], np.where(valid, t, np.nan), t_detected)
    input_detected = np.where(first, est, input_detected)
    # Step 9: the reset.
    row_valid = valid.any(axis=1)
    t_valid = np.where(new | row_valid, t, state.t_valid)
    reset = np.zeros(rows, dtype=bool)
    if params.reset_after_ms is not None:
        reset = ~row_valid & (t - t_valid >= params.reset_after_ms)
    # Step 10: the rows.
    last_score = np.where(keypoints.present, keypoints.instance_score, state.last_score)
    last_track = np.where(keypoints.present, keypoints.track_ids, state.last_track)
    last_side = np.where(keypoints.present, keypoints.side, state.last_side)
    shown = ~np.isnan(xy).any(axis=2)
    present = shown.any(axis=1)
    # Step 11: a missing point has the score 0. With no `filter_z`, only a detected point has a z.
    if params.filter_z:
        # The z axis gives the z, also of a held point. On the first frame of a row it is the z of a valid point.
        depth = np.where(new[:, None], est[..., 2], output[..., 2])
    else:
        depth = None if keypoints.z is None else np.where(t_detected == t, keypoints.z, np.nan)
    out = InstanceKeypoints(
        keypoints.point_names, np.where(present[:, None, None], xy, np.nan), np.where(shown, keypoints.score, 0.0),
        np.where(shown, keypoints.raw_score, 0.0), np.where(present, last_score, 0.0),
        present, np.where(present, last_track, -1), depth, np.where(present, last_side, -1),
    )
    new_state = SmoothKeypointsState(
        last_t=float(t), has_state=~reset, est=est, d=d, v=v, cov=cov, t_detected=t_detected, input_detected=input_detected, t_valid=t_valid,
        last_score=last_score, last_track=last_track, last_side=last_side,
    )
    return {"keypoints": out}, new_state
