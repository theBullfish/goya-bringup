"""LiDAR driver abstraction.

Concrete vendors (Ouster, Livox, Velodyne) differ mostly in how you open the
stream and how their packets carry timestamps. Subclass ``LidarSensor`` and fill
the TODOs with the vendor SDK or a ROS 2 subscription.

Payload contract: each ``Sample.payload`` is one sweep as an (N, 4) float32
array of (x, y, z, intensity) in the sensor frame. ``Sample.t_sync`` must be the
sweep reference time in the common clock (GPS time when PPS/PTP is configured).
"""

from __future__ import annotations

import time
from typing import Any

from .base import Sample, Sensor, SensorStatus


class LidarSensor(Sensor):
    """Base lidar driver. Subclass per vendor."""

    def __init__(self, sensor_id: str, config: dict[str, Any]):
        super().__init__(sensor_id, config)
        self.rate_hz: float = float(config.get("rate_hz", 10))
        self.has_builtin_imu: bool = bool(config.get("has_builtin_imu", False))

    def open(self) -> None:
        # TODO: connect using config["connection"] and configure the sensor's
        # time source (PPS+NMEA or PTP) so packet timestamps are in GPS time.
        # On success set self.status = SensorStatus.OK.
        raise NotImplementedError("Select a concrete lidar driver (e.g. OusterLidar)")

    def poll(self) -> list[Sample]:
        # TODO: drain completed sweeps from the SDK ring buffer; build (N,4)
        # arrays; set t_sync from the sweep's disciplined timestamp.
        raise NotImplementedError

    def close(self) -> None:
        # TODO: stop the stream; idempotent.
        self.status = SensorStatus.INIT


class OusterLidar(LidarSensor):
    """Ouster OS-series via the ouster-sdk (or the ROS 2 ouster driver).

    Sync: configure TIMESTAMP_MODE to PTP (TIME_FROM_PTP_1588) or NMEA+PPS so the
    column timestamps are GPS time. See docs/time-sync.md.
    """

    def open(self) -> None:
        # TODO: from ouster.sdk import client; open SensorScanSource at
        # config["connection"]; set timestamp mode to PTP/PPS; self.status = OK.
        raise NotImplementedError("Wire up ouster-sdk here")

    def poll(self) -> list[Sample]:
        raise NotImplementedError


class SimLidar(LidarSensor):
    """Synthetic lidar for testing the orchestrator without hardware.

    Emits empty sweeps at the configured rate so you can exercise the capture
    loop, recorder, and health monitor end-to-end on a laptop.
    """

    def open(self) -> None:
        self._last = time.monotonic()
        self.status = SensorStatus.OK

    def poll(self) -> list[Sample]:
        now = time.monotonic()
        if now - self._last < 1.0 / self.rate_hz:
            return []
        self._last = now
        import numpy as np  # local import; numpy only needed for real payloads

        cloud = np.zeros((0, 4), dtype=np.float32)
        return [Sample(self.sensor_id, t_mono=now, t_sync=time.time(), payload=cloud)]

    def close(self) -> None:
        self.status = SensorStatus.INIT


DRIVERS = {"ouster": OusterLidar, "sim": SimLidar}
# TODO: add "livox", "velodyne" entries as you implement them.
