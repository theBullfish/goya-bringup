"""GNSS / INS driver abstraction.

Provides global pose and — critically — the common time reference (PPS/GPS time)
the rest of the rig disciplines to. Also the source of the trajectory used to
deskew lidar and interpolate per-frame pose offline.

Payload contract: ``Sample.payload`` is a ``dict`` with at least:
    lat, lon, alt       (WGS84)
    quat                (orientation, ENU, [x, y, z, w])
    fix                 ("no_fix" | "single" | "rtk_float" | "rtk_fixed")
    vel                 (ENU velocity, m/s)   [optional but useful for deskew]
``Sample.t_sync`` is GPS time.
"""

from __future__ import annotations

import time
from typing import Any

from .base import Sample, Sensor, SensorStatus


class GnssInsSensor(Sensor):
    """Base GNSS/INS driver."""

    def __init__(self, sensor_id: str, config: dict[str, Any]):
        super().__init__(sensor_id, config)
        self.rate_hz: float = float(config.get("rate_hz", 100))
        self.rtk_enabled: bool = bool(config.get("rtk", {}).get("enabled", False))

    def open(self) -> None:
        raise NotImplementedError("Select a concrete GNSS/INS driver")

    def poll(self) -> list[Sample]:
        raise NotImplementedError

    def close(self) -> None:
        self.status = SensorStatus.INIT


class UbloxF9P(GnssInsSensor):
    """u-blox ZED-F9P. RTK corrections via NTRIP; PPS out for rig-wide sync.

    The F9P alone gives position + heading (with moving-base) but not full
    attitude; fuse with an IMU (the lidar's built-in one is often enough) in the
    offline pipeline for a smooth trajectory. Emit fix quality every sample so
    health and the exporter can filter by it.
    """

    def open(self) -> None:
        # TODO: open serial config["connection"]; start NTRIP client if RTK
        # enabled; parse UBX/NMEA; verify PPS is present. self.status = OK once a
        # valid fix arrives (DEGRADED while fix < rtk_fixed if RTK expected).
        raise NotImplementedError("Wire up the u-blox parser + NTRIP client here")

    def poll(self) -> list[Sample]:
        raise NotImplementedError


class SimGnssIns(GnssInsSensor):
    """Synthetic pose source for hardware-free testing."""

    def open(self) -> None:
        self._last = time.monotonic()
        self.status = SensorStatus.OK

    def poll(self) -> list[Sample]:
        now = time.monotonic()
        if now - self._last < 1.0 / self.rate_hz:
            return []
        self._last = now
        payload = {
            "lat": 0.0, "lon": 0.0, "alt": 0.0,
            "quat": [0.0, 0.0, 0.0, 1.0],
            "fix": "rtk_fixed",
            "vel": [0.0, 0.0, 0.0],
        }
        return [Sample(self.sensor_id, t_mono=now, t_sync=time.time(), payload=payload)]

    def close(self) -> None:
        self.status = SensorStatus.INIT


DRIVERS = {"ublox_f9p": UbloxF9P, "sim": SimGnssIns}
# TODO: add "integrated_ins" for a turnkey INS unit.
