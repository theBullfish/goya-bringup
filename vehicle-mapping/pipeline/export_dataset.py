"""Export a recorded drive into an ML-ready dataset.

Keys frames to the lidar sweep (the slowest, most structured stream), deskews
each cloud, associates the nearest camera frame(s) and an interpolated pose, and
writes the layout documented in docs/dataset-format.md.

Crucially, it records per-frame provenance — sync residual, GNSS fix, drop flags
— so you can filter the dataset by quality at training time instead of trusting
every frame blindly.

Usage:
    python -m pipeline.export_dataset \
        --drive /data/drives/20260614_010203 \
        --calibration config/calibration.yaml \
        --out /data/datasets/20260614_010203
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict, dataclass


@dataclass
class FrameProvenance:
    frame_id: int
    lidar_ts: float
    cam_sync_residual_ms: dict[str, float]
    pose_source: str
    gnss_fix: str
    dropped: bool


def _read_drive(drive_dir: str):
    """Load recorded streams from a drive directory.

    Returns iterables of lidar sweeps, camera frames, and poses, each carrying a
    t_sync timestamp. Implementation depends on the recorder backend used during
    capture (raw index.jsonl vs. rosbag2).
    """
    # TODO: detect backend (presence of index.jsonl vs a rosbag2 metadata.yaml)
    # and load accordingly. Yield timestamped samples per modality.
    raise NotImplementedError("Implement loaders for raw + rosbag2 drives")


def _nearest(frames, t: float):
    """Return (frame, residual_seconds) for the camera frame closest to t."""
    # TODO: binary search over frame timestamps.
    raise NotImplementedError


def export(drive_dir: str, calibration_path: str, out_dir: str,
           max_residual_ms: float = 10.0) -> None:
    os.makedirs(os.path.join(out_dir, "frames"), exist_ok=True)

    # Snapshot the calibration actually used, alongside the data.
    if os.path.exists(calibration_path):
        with open(calibration_path) as f:
            calib_text = f.read()
        with open(os.path.join(out_dir, "calibration.yaml"), "w") as f:
            f.write(calib_text)

    # --- main loop (skeleton) ---------------------------------------------
    # lidar, cameras, poses = _read_drive(drive_dir)
    # trajectory = build_trajectory(poses)
    # for i, sweep in enumerate(lidar):
    #     cloud = deskew_sweep(sweep.points, sweep.point_times, trajectory, sweep.t)
    #     pose = trajectory.pose_at(sweep.t)
    #     residuals = {}
    #     for cam in cameras:
    #         frame, res = _nearest(cam.frames, sweep.t)
    #         residuals[cam.id] = res * 1000.0
    #         write_image(out_dir, i, cam.id, frame)
    #     write_cloud(out_dir, i, cloud)
    #     write_pose(out_dir, i, pose)
    #     prov = FrameProvenance(
    #         frame_id=i, lidar_ts=sweep.t, cam_sync_residual_ms=residuals,
    #         pose_source=pose_source(pose), gnss_fix=sweep.meta["gnss_fix"],
    #         dropped=any(r > max_residual_ms for r in residuals.values()),
    #     )
    #     write_json(out_dir, i, "frame.json", asdict(prov))
    # ----------------------------------------------------------------------

    meta = {
        "drive": os.path.basename(drive_dir.rstrip("/")),
        "format": "vehicle-mapping/v0 (KITTI/nuScenes-like)",
        "frame_clock": "lidar_sweep",
        "max_residual_ms": max_residual_ms,
    }
    with open(os.path.join(out_dir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)

    raise NotImplementedError(
        "Export skeleton in place. Implement _read_drive, deskew wiring, and the "
        "per-frame writers (see commented main loop above)."
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Export a drive to an ML dataset")
    ap.add_argument("--drive", required=True, help="recorded drive directory")
    ap.add_argument("--calibration", required=True, help="calibration.yaml")
    ap.add_argument("--out", required=True, help="output dataset directory")
    ap.add_argument("--max-residual-ms", type=float, default=10.0,
                    help="flag frames whose camera sync residual exceeds this")
    args = ap.parse_args()
    export(args.drive, args.calibration, args.out, args.max_residual_ms)


if __name__ == "__main__":
    main()
