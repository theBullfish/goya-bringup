# Calibration

Two kinds, both required before exported data is usable.

## Intrinsics (per camera)

The lens model: focal lengths, principal point, distortion. Without it you can't
project 3D lidar points to the right pixels.

- Print a checkerboard or ChArUco target, capture ~30 views at varied
  angles/distances filling the frame.
- Solve with OpenCV (`cv2.calibrateCamera`) or the ROS `camera_calibration`
  package.
- Store the result in `config/calibration.yaml` under each camera.

Redo intrinsics if you change lens, focus, or resolution.

## Extrinsics (sensor → sensor rigid transforms)

The 6-DoF transform between every sensor and a common **base frame** (typically
the lidar, or a defined vehicle origin). This is what lets you fuse them.

### LiDAR ↔ camera
- Target-based: show a board visible to both; match the plane/corners in the
  point cloud and the image. Tools: `lidar_camera_calibration`,
  `direct_visual_lidar_calibration`, Autoware's calibration tools.
- Targetless: match edges/intensity across a scene; refine by minimizing
  reprojection error. Good for fine-tuning.

### LiDAR ↔ IMU/INS
- Often shipped by the vendor for built-in IMUs; otherwise estimate during a
  motion sequence (the SLAM/INS package usually exposes this).

### Sensor → vehicle origin
- Measure the lever arms (antenna phase center, lidar center) relative to a fixed
  vehicle point. Needed so georeferenced poses refer to a consistent origin.

## Static calibration capture

Before any driving, do a dedicated **stationary** capture of the calibration
target(s). `capture/orchestrator.py` supports a `--calib` mode that records a
short, labeled segment for exactly this. Keep these recordings — you re-run the
solvers offline and can improve calibration later without re-driving.

## Storing results

All calibration lives in `config/calibration.yaml`:

```yaml
cameras:
  cam_front:
    intrinsics: { fx: ..., fy: ..., cx: ..., cy: ..., dist: [k1,k2,p1,p2,k3] }
    extrinsics_to_base: [ ... 4x4 ... ]   # lidar -> camera
lidar:
  to_base: [ ... 4x4 ... ]                # identity if lidar IS the base frame
gnss_ins:
  lever_arm_m: [x, y, z]
```

The export pipeline reads this file; nothing in `capture/` needs it at drive
time (capture just records raw + timestamps).
