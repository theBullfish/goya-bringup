"""Recording backends.

Persists every sample with its synchronized timestamp. We never drop data to
"keep up" — if the disk can't keep pace, that surfaces via the health monitor as
a hardware problem rather than silent data loss.

Two backends:
  - rosbag2: recommended; integrates with the ROS ecosystem and existing tools.
  - raw:     simple per-sensor files; no ROS dependency. Good for getting going.
"""

from __future__ import annotations

import abc
import json
import os
from typing import Any

from .sensors.base import Sample


class Recorder(abc.ABC):
    @abc.abstractmethod
    def open(self) -> None: ...

    @abc.abstractmethod
    def write(self, sample: Sample) -> None: ...

    @abc.abstractmethod
    def close(self) -> None: ...

    def __enter__(self) -> "Recorder":
        self.open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class RawRecorder(Recorder):
    """Minimal, dependency-free backend.

    Layout::

        <path>/<drive_id>/
            index.jsonl                 # one line per sample (id, ts, file)
            <sensor_id>/<seq>.<ext>     # payloads, when persisted to a file

    Large payloads (clouds/images) are written with the driver's chosen encoder;
    here we record the index and leave payload serialization as a TODO so you can
    pick formats (e.g. .bin for clouds, .jpg for images) deliberately.
    """

    def __init__(self, path: str, drive_id: str):
        self.root = os.path.join(path, drive_id)
        self._index = None
        self._seq: dict[str, int] = {}

    def open(self) -> None:
        os.makedirs(self.root, exist_ok=True)
        self._index = open(os.path.join(self.root, "index.jsonl"), "a")

    def write(self, sample: Sample) -> None:
        assert self._index is not None, "Recorder not open"
        seq = self._seq.get(sample.sensor_id, 0)
        self._seq[sample.sensor_id] = seq + 1
        # TODO: serialize sample.payload to <sensor_id>/<seq>.<ext> per modality.
        record: dict[str, Any] = {
            "sensor_id": sample.sensor_id,
            "seq": seq,
            "t_sync": sample.t_sync,
            "t_mono": sample.t_mono,
            "meta": sample.meta,
        }
        self._index.write(json.dumps(record) + "\n")

    def close(self) -> None:
        if self._index is not None:
            self._index.flush()
            self._index.close()
            self._index = None


class Rosbag2Recorder(Recorder):
    """ROS 2 rosbag2 backend (recommended).

    Lets you reuse vendor drivers and the standard recording/replay tooling.
    """

    def __init__(self, path: str, drive_id: str):
        self.uri = os.path.join(path, drive_id)

    def open(self) -> None:
        # TODO: import rosbag2_py; create a SequentialWriter at self.uri; declare
        # a topic per sensor with the right message type. Convert Sample.payload
        # to PointCloud2 / Image / NavSatFix+Imu and stamp header.stamp = t_sync.
        raise NotImplementedError("Wire up rosbag2_py SequentialWriter here")

    def write(self, sample: Sample) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass


def make_recorder(backend: str, path: str, drive_id: str) -> Recorder:
    if backend == "raw":
        return RawRecorder(path, drive_id)
    if backend == "rosbag2":
        return Rosbag2Recorder(path, drive_id)
    raise ValueError(f"unknown storage backend: {backend!r}")
