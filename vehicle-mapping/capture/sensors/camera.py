"""Camera driver abstraction.

Payload contract: ``Sample.payload`` is one frame as an (H, W, 3) uint8 array
(BGR or RGB — record which in meta). ``Sample.t_sync`` must be the **exposure**
time in the common clock, ideally derived from the hardware trigger instant, not
the bus-delivery time. See docs/time-sync.md on why this matters at speed.
"""

from __future__ import annotations

import time
from typing import Any

from .base import Sample, Sensor, SensorStatus


class CameraSensor(Sensor):
    """Base camera driver. Subclass per backend."""

    def __init__(self, sensor_id: str, config: dict[str, Any]):
        super().__init__(sensor_id, config)
        self.resolution = tuple(config.get("resolution", [1920, 1080]))
        self.rate_hz: float = float(config.get("rate_hz", 20))
        self.hardware_trigger: bool = bool(config.get("hardware_trigger", False))
        self.shutter: str = config.get("shutter", "global")

    def open(self) -> None:
        raise NotImplementedError("Select a concrete camera driver (e.g. V4L2Camera)")

    def poll(self) -> list[Sample]:
        raise NotImplementedError

    def close(self) -> None:
        self.status = SensorStatus.INIT


class V4L2Camera(CameraSensor):
    """USB / V4L2 camera via OpenCV.

    NOTE: a plain V4L2 USB cam usually can't hardware-trigger; without a trigger,
    t_sync is host arrival minus a measured latency offset (degraded sync). For
    ML data at speed prefer a triggerable GMSL/FLIR camera. Warn loudly if
    hardware_trigger is requested but unsupported.
    """

    def open(self) -> None:
        # TODO: import cv2; open VideoCapture(config["connection"]); set
        # resolution/FPS; if hardware_trigger requested, configure the trigger
        # and stamp t_sync from the trigger instant. self.status = OK.
        raise NotImplementedError("Wire up cv2.VideoCapture here")

    def poll(self) -> list[Sample]:
        raise NotImplementedError


class SimCamera(CameraSensor):
    """Synthetic camera for hardware-free testing of the capture loop."""

    def open(self) -> None:
        self._last = time.monotonic()
        self.status = SensorStatus.OK

    def poll(self) -> list[Sample]:
        now = time.monotonic()
        if now - self._last < 1.0 / self.rate_hz:
            return []
        self._last = now
        import numpy as np

        w, h = self.resolution
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        return [Sample(self.sensor_id, t_mono=now, t_sync=time.time(),
                       payload=frame, meta={"encoding": "bgr8"})]

    def close(self) -> None:
        self.status = SensorStatus.INIT


DRIVERS = {"v4l2": V4L2Camera, "sim": SimCamera}
# TODO: add "gmsl", "flir" entries as you implement them.
