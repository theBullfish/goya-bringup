"""Motion-compensate (deskew) lidar sweeps.

A spinning lidar paints a 360 deg sweep over ~100 ms. While it sweeps, the
vehicle moves — at 50 km/h that's ~1.4 m across one sweep — so points captured
early and late in the sweep are expressed from different vehicle positions. Left
uncorrected the cloud smears, and projection into the camera drifts.

Fix: give each point its own capture time, look up the vehicle pose at that time
from the INS trajectory, and transform every point into a single reference pose
(conventionally the sweep's mid or start time).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Pose:
    """6-DoF pose in a local metric frame, with a timestamp (GPS seconds)."""

    t: float
    xyz: tuple[float, float, float]
    quat: tuple[float, float, float, float]  # [x, y, z, w]


class Trajectory:
    """Time-ordered poses from the INS, with interpolation.

    Build this from the GNSS/INS stream (optionally fused with IMU) before
    deskewing. ``pose_at`` interpolates position linearly and orientation via
    SLERP so each lidar point can be placed at its exact capture instant.
    """

    def __init__(self, poses: list[Pose]):
        self.poses = sorted(poses, key=lambda p: p.t)

    def pose_at(self, t: float) -> Pose:
        # TODO: binary-search the bracketing poses; lerp xyz, slerp quat.
        raise NotImplementedError("Implement interpolation over self.poses")


def deskew_sweep(points, point_times, trajectory: "Trajectory", t_ref: float):
    """Return a deskewed (N, >=3) array.

    Args:
        points:      (N, C) array; columns 0:3 are x, y, z in the sensor frame.
        point_times: (N,) per-point capture times (GPS seconds). Most lidars
                     provide a per-point/per-column timestamp; use it.
        trajectory:  INS trajectory covering the sweep.
        t_ref:       reference time all points are transformed into.

    For each point: T = pose_at(t_ref)^-1 @ pose_at(point_times[i]); apply T to
    the point. Vectorize once correctness is confirmed.
    """
    # TODO: implement using trajectory.pose_at; keep non-xyz columns
    # (e.g. intensity) untouched.
    raise NotImplementedError
