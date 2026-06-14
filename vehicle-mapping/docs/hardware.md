# Hardware

A mobile mapping rig for ML data is always a **sensor pod**, not a lone lidar.
You need geometry (lidar), appearance (camera), and motion (GNSS/INS), plus
compute to log it all and a clock to tie them together.

## The five subsystems

| Subsystem | Job | Notes |
|---|---|---|
| LiDAR | 3D geometry / point cloud | The map's skeleton |
| Camera(s) | Color & semantics | Most ML labels come from images; lidar is projected in |
| GNSS (RTK/PPK) | Global position | RTK gives cm-level; also the PPS time source |
| IMU / INS | Orientation + motion between GPS fixes | Enables deskew and pose at sensor rate |
| Compute + storage | Log the firehose | Fast NVMe; a drive is 100s of GB |

The GNSS+IMU fusion is what turns car-relative scans into a globally consistent
map. Many lidars ship with a built-in IMU that's fine for deskew, but you still
want a proper GNSS/INS for global pose.

## Reference builds by tier

### Tier 1 — DIY (~$2k–$6k)  ← recommended starting point
- **LiDAR:** Livox Mid-360 (cheap, built-in IMU, great SLAM support) or Ouster
  OS1-32/64 (360°, rugged, clean ROS driver).
- **Camera:** 1–3 global-shutter USB3/GMSL cameras (Arducam, FLIR Blackfly,
  e-con). **Global shutter matters** — rolling shutter smears at speed and
  wrecks lidar-camera projection.
- **GNSS:** u-blox ZED-F9P (RTK) + an NTRIP correction subscription, or a local
  base station. Exposes a **PPS** pin — your time-sync anchor.
- **IMU:** the lidar's built-in IMU for deskew; optionally a dedicated MEMS IMU
  (e.g. an ICM-class part) for better pose.
- **Compute:** NVIDIA Jetson Orin (if you want onboard inference) **or** an x86
  mini-PC (NUC class) for simpler recording. NVMe SSD, ideally a fast external
  for swapping between drives.
- **Software:** ROS 2 Humble + FAST-LIO2 / LIO-SAM for SLAM; CloudCompare /
  Open3D for inspection.

### Tier 2 — Prosumer integrated pod (~$20k–$150k)
Pre-calibrated lidar + INS + cameras in one housing. Far less integration pain,
survey-grade pose. e.g. GreenValley LiAir, Emesent, Stonex; sensor cores from
Hesai / Ouster / RoboSense.

### Tier 3 — Professional mobile mapping (~$200k+)
Turnkey, cm-accurate: Leica Pegasus, Trimble MX9, RIEGL VMX, Teledyne Optech.
Overkill for personal ML data unless you need survey accuracy.

## LiDAR specs that matter for ML data

- **Channels / vertical resolution** (16 → 128): denser vertical detail; 64 is a
  sweet spot, matches a lot of pretrained models trained on 64-beam data.
- **Points/sec & range:** denser, longer = more usable labels per frame.
- **Returns (dual/multi):** see partially through foliage and glass.
- **Built-in IMU:** big convenience for deskew and SLAM.
- **FoV:** 360° spinning for full surround; solid-state forward-facing if you
  only care about the driving direction (cheaper, more robust, no moving parts).

## Camera notes

- **Global shutter, hardware-triggerable.** You want to trigger exposure off the
  GNSS PPS (or a derived strobe) so image timestamps are exact, not "whenever USB
  delivered the frame."
- Wide FoV or multiple cameras to cover the lidar's horizontal span.
- Log raw/least-compressed you can afford; you can always compress later.

## Buy-order gotcha

Decide your **time-sync strategy (`docs/time-sync.md`) before buying.** It
dictates whether your camera needs a hardware trigger input, whether your lidar
must accept PPS/PTP, and whether you need a PPS-capable GNSS. Buying sensors that
can't share a clock is the most expensive beginner mistake.
