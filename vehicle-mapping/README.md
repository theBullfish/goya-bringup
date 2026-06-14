# vehicle-mapping

A DIY **mobile mapping** rig for collecting multi-sensor ML training data from a
vehicle. LiDAR + camera + GNSS/INS, time-synchronized and calibrated, recorded to
disk while you drive, then exported into ML-ready datasets.

> Scope: **private data collection** for your own ML training. No public release.
> You are responsible for following local laws on recording in public spaces.

## What this is for

The goal is not just a nice-looking point cloud — it's **training data**. That
means every frame needs three things to be true:

1. **Synchronized** — the lidar sweep, each camera frame, and the vehicle pose all
   carry timestamps from a common clock, aligned to the millisecond.
2. **Calibrated** — we know the exact rigid transform between every sensor
   (extrinsics) and each camera's lens model (intrinsics).
3. **Georeferenced** — every frame has a global pose (lat/lon/alt + orientation)
   from fused GNSS+IMU, so frames stitch into a consistent map.

Get those right and you can auto-label (project lidar into images, carry boxes
across frames, build occupancy/BEV maps). Get them wrong and the data is noise.

## Architecture at a glance

```
   ┌─────────┐   ┌─────────┐   ┌──────────┐
   │  LiDAR  │   │ Camera  │   │ GNSS/INS │
   └────┬────┘   └────┬────┘   └────┬─────┘
        │ points      │ images      │ pose + PPS
        ▼             ▼             ▼
   ┌──────────────────────────────────────┐
   │  capture/orchestrator  (time sync,    │
   │  health monitoring, recording control)│
   └───────────────────┬──────────────────┘
                       │  rosbag2 / raw logs
                       ▼
   ┌──────────────────────────────────────┐
   │  pipeline/  (deskew, calibrate,       │
   │  export → KITTI/nuScenes-style)       │
   └───────────────────┬──────────────────┘
                       ▼
                  ML training set
```

See [`docs/architecture.md`](docs/architecture.md) for the full data flow.

## Repository layout

```
vehicle-mapping/
├── config/
│   └── sensors.example.yaml     # describe your rig: sensors, topics, sync source
├── capture/                     # runs on the vehicle while driving
│   ├── orchestrator.py          # main loop: start sensors, record, watch health
│   ├── recorder.py              # writes synchronized streams to disk
│   ├── health.py                # drop/skew/GPS-fix monitoring
│   └── sensors/                 # hardware-agnostic sensor abstractions
│       ├── base.py
│       ├── lidar.py
│       ├── camera.py
│       └── gnss_ins.py
├── pipeline/                    # runs offline, after a drive
│   ├── deskew.py                # motion-compensate lidar sweeps
│   └── export_dataset.py        # rosbag/raw → ML dataset
└── docs/
    ├── architecture.md
    ├── hardware.md              # reference parts lists by budget tier
    ├── time-sync.md             # THE critical part — read this first
    ├── calibration.md           # intrinsics + extrinsics
    └── dataset-format.md        # on-disk layout of exported data
```

## Where to start

1. Read [`docs/hardware.md`](docs/hardware.md) and pick a sensor tier.
2. Read [`docs/time-sync.md`](docs/time-sync.md) — decide your sync strategy
   **before** buying, because it constrains which sensors you can use.
3. Copy `config/sensors.example.yaml` → `config/sensors.yaml` and describe your rig.
4. Implement the hardware-specific bits in `capture/sensors/` (the base classes
   define the contract; the concrete drivers have clear `TODO`s).
5. Do a static calibration capture, then a slow test drive.
6. Run `pipeline/export_dataset.py` and inspect the output.

## Status

Early scaffold. The structure, contracts, configs, and docs are in place; the
hardware-specific driver bodies are stubbed with `TODO`s so you can drop in the
sensor SDK you end up choosing without reshaping the project.
