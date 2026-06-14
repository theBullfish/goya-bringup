# Time synchronization — read this first

If you remember one thing from this whole project: **the data is only as good as
your timestamps.** For ML training, a 30 ms misalignment between lidar and camera
at 50 km/h is ~0.4 m of error — enough that projected lidar points land on the
wrong object and any auto-labeling is garbage.

## The clock hierarchy (best → worst)

### 1. PTP / hardware PPS (best — aim for this)
- A **GNSS receiver** outputs a **PPS** (pulse-per-second) signal locked to GPS
  time, accurate to sub-microsecond.
- Sensors that accept PPS (most lidars, GMSL cameras) discipline their internal
  clock to it. Everyone shares **GPS time**.
- Cameras are **hardware-triggered** off PPS (or a divided strobe), so exposure
  happens at a known instant, not "whenever the bus delivered it."
- Compute syncs via **PTP** (IEEE-1588) or chrony-disciplined-to-PPS so host
  timestamps agree too.
- Result: every sample carries a GPS-time timestamp; alignment is sub-ms.

### 2. Software/driver timestamps with offset estimation (workable)
- Each sensor is timestamped by the host on arrival; you measure and subtract the
  per-sensor latency (bus + driver) you characterized during calibration.
- Good enough for slow drives and forgiving labels; risky at speed.

### 3. "Trust the wall clock" (don't)
- Three sensors, three free-running clocks, NTP at best. Skew drifts, frames
  smear. Fine for a hobby point cloud, **not** for training data.

## Recommended DIY setup

- **GNSS:** u-blox ZED-F9P → provides PPS + NMEA/UBX with GPS time.
- **LiDAR:** feed it PPS + a time message (NMEA `$GPRMC` or PTP, per vendor).
  Ouster takes PTP or NMEA+PPS; Livox takes PPS+GPRMC.
- **Camera:** wire PPS (or a 10–20 Hz strobe derived from it) into the camera's
  hardware trigger input. Each frame's timestamp = trigger instant.
- **Host:** run `chrony`/`ptp4l` disciplined to PPS so OS timestamps on anything
  *not* hardware-synced (e.g. a USB IMU) are still close.

## What `capture/health.py` checks at runtime

- **GNSS fix quality** (no fix → no valid PPS/time → flag loudly).
- **Inter-sensor skew:** rolling estimate of lidar-vs-camera-vs-pose timestamp
  spread; alarm past a threshold (e.g. >5 ms).
- **PPS presence:** is the pulse actually arriving? A disconnected PPS wire is
  silent and ruins a whole drive.

## Verifying sync after a drive

Project a lidar sweep into the matching camera frame (the export pipeline can
emit overlays). On a scene with a pole or sign edge while moving, misalignment
shows up immediately as lidar points sliding off the edge. If they sit on it,
your sync is good.
