# Dataset format

`pipeline/export_dataset.py` turns a raw drive into an ML-ready dataset. The
layout borrows from KITTI/nuScenes so existing tooling and dataloaders mostly
"just work."

## On-disk layout

```
<dataset_root>/
├── meta.json                 # sensors, calibration snapshot, drive info
├── calibration.yaml          # copy of calibration used for this export
├── frames/
│   ├── 000000/
│   │   ├── lidar.bin         # Nx4 float32 (x, y, z, intensity), deskewed
│   │   ├── cam_front.jpg     # nearest synced image(s)
│   │   ├── pose.json         # global pose at frame time (lat/lon/alt, quat)
│   │   └── frame.json        # timestamps, sync residuals, sensor health flags
│   ├── 000001/
│   └── ...
└── poses.txt                 # full trajectory (one row per frame)
```

## Frame clock

Frames are keyed to the **lidar sweep** (the slowest, most structured stream).
For each sweep we:

1. Deskew the cloud using the INS trajectory (`pipeline/deskew.py`).
2. Pick the camera frame(s) nearest the sweep's reference timestamp; record the
   residual in `frame.json` so you can filter out poorly-synced frames later.
3. Interpolate the INS pose to the sweep time and write `pose.json`.

## `frame.json` (provenance — keep it honest)

```json
{
  "frame_id": 123,
  "lidar_ts": 1718323456.123456,
  "cam_front_ts": 1718323456.121980,
  "cam_front_sync_residual_ms": 1.48,
  "pose_source": "ins_rtk_fixed",
  "health": { "gnss_fix": "rtk_fixed", "dropped": false }
}
```

Recording sync residual and pose source per frame lets you **filter the dataset
by quality** at training time — e.g. drop frames where `sync_residual_ms > 5` or
`gnss_fix != rtk_fixed`. This is the difference between a dataset you trust and
one you guess about.

## Coordinates

- **lidar.bin**: sensor frame (base frame), right-handed, x forward.
- **pose**: global (WGS84 lat/lon/alt + orientation quaternion in ENU).
- Camera projection uses `calibration.yaml` extrinsics/intrinsics; the export can
  optionally emit projected-lidar overlays for a sanity check.
