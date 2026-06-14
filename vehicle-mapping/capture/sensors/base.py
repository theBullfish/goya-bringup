"""The sensor contract.

Every sensor — lidar, camera, GNSS/INS — produces timestamped ``Sample``s and
exposes a uniform lifecycle so the orchestrator can treat them identically.

A driver can be backed by a ROS 2 subscription or a direct SDK thread; the
orchestrator does not care which, as long as it honors this interface.
"""

from __future__ import annotations

import abc
import enum
from dataclasses import dataclass, field
from typing import Any


class SensorStatus(enum.Enum):
    """Coarse health state, surfaced by ``capture/health.py``."""

    INIT = "init"          # constructed, not opened
    OK = "ok"              # streaming, synced, healthy
    DEGRADED = "degraded"  # streaming but a soft problem (skew, low GNSS fix)
    FAILED = "failed"      # not producing usable data


@dataclass
class Sample:
    """One timestamped reading from a sensor.

    ``t_mono`` is the host monotonic clock at receipt (for drop/latency math).
    ``t_sync`` is the synchronized timestamp in the common clock domain — GPS
    time when PPS/PTP is used. ``t_sync`` is what the dataset is keyed on, so a
    driver must fill it from the sensor's disciplined clock, NOT from wall time,
    whenever hardware sync is available.
    """

    sensor_id: str
    t_mono: float                       # host monotonic seconds
    t_sync: float                       # common-clock seconds (GPS time under PPS)
    payload: Any                        # point cloud / image / pose, driver-defined
    meta: dict[str, Any] = field(default_factory=dict)


class Sensor(abc.ABC):
    """Lifecycle contract for every sensor.

    Typical use by the orchestrator::

        s.open()
        while running:
            for sample in s.poll():
                recorder.write(sample)
        s.close()
    """

    def __init__(self, sensor_id: str, config: dict[str, Any]):
        self.sensor_id = sensor_id
        self.config = config
        self.status = SensorStatus.INIT

    @abc.abstractmethod
    def open(self) -> None:
        """Connect to the hardware and begin streaming. Raise on failure."""

    @abc.abstractmethod
    def poll(self) -> list[Sample]:
        """Return samples received since the last call (non-blocking, may be empty)."""

    @abc.abstractmethod
    def close(self) -> None:
        """Stop streaming and release the hardware. Must be idempotent."""

    def health(self) -> SensorStatus:
        """Current health. Drivers update ``self.status`` as they stream."""
        return self.status

    def __enter__(self) -> "Sensor":
        self.open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
