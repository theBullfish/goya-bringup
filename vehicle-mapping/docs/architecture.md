# Architecture

## Design goals

- **Capture is dumb and reliable; processing is smart and offline.** On the
  vehicle we do the minimum: timestamp, monitor, and write to disk. All the
  expensive, fallible work (deskewing, calibration refinement, labeling, export)
  happens later where we can re-run it as many times as we like.
- **Hardware-agnostic core.** The orchestrator talks to sensors through abstract
  interfaces (`capture/sensors/base.py`). Swapping a Livox for an Ouster, or a
  ZED-F9P for an integrated INS, should touch one driver file, not the whole rig.
- **Config-driven.** A single `config/sensors.yaml` describes the rig. No sensor
  topology is hard-coded.

## Data flow

### 1. On the vehicle (`capture/`)

```
sensors/*  ──►  orchestrator  ──►  recorder  ──►  disk (rosbag2 or raw)
                    │
                    └──►  health  ──►  console / status LED
```

- Each **sensor driver** produces timestamped samples on its own thread.
- The **orchestrator** owns the lifecycle: open sensors, verify they're synced
  and healthy, start/stop recording on command, shut down cleanly.
- The **recorder** persists everything with its capture timestamp. We never drop
  data to "keep up" — if disk can't keep pace, that's a hardware problem we
  surface, not silently paper over.
- The **health** monitor watches frame-drop rate, inter-sensor time skew, GNSS
  fix quality, and free disk. A bad drive should be visibly bad *during* the
  drive, not discovered a week later.

### 2. Offline (`pipeline/`)

```
raw log ──► deskew ──► (calibration applied) ──► export_dataset ──► ML set
```

- **deskew** motion-compensates each lidar sweep. A spinning lidar paints a
  360° frame over ~100 ms; at 50 km/h the vehicle moves ~1.4 m during that
  sweep, smearing the cloud. We use the INS trajectory to undistort it.
- **export_dataset** synchronizes streams onto a common frame clock (usually the
  lidar sweep), associates the nearest camera frames and interpolated pose, and
  writes the ML dataset layout (see `docs/dataset-format.md`).

## The three pillars (don't skip any)

| Pillar | Owned by | Failure mode if wrong |
|---|---|---|
| Time sync | hardware + `capture/health` | Lidar points land on the wrong pixels; boxes drift between frames |
| Calibration | `pipeline` + `docs/calibration.md` | Constant spatial offset; projection never lines up |
| Georeferencing | GNSS/INS fusion | Frames don't stitch; map curves/doubles |

## Why ROS 2 (recommended, not required)

ROS 2 (Humble or newer) gives you, for free, the things that are tedious to build
well: per-message timestamps, `rosbag2` recording, existing vendor drivers
(Ouster, Livox, Velodyne, most GNSS), and a huge ecosystem of SLAM/calibration
tools. The `capture/sensors` interfaces are written so a driver can be backed by
a ROS 2 subscription **or** a direct SDK call. If you'd rather avoid ROS, the
same interfaces work over raw SDK threads — you just give up the off-the-shelf
recorder and have to write more glue.
