"""Capture orchestrator — the on-vehicle entry point.

Reads config/sensors.yaml, builds the sensors described there, then runs the
capture loop: poll every sensor, record every sample, and report health once a
second. Ctrl-C stops cleanly.

Usage:
    python -m capture.orchestrator --config config/sensors.yaml
    python -m capture.orchestrator --config config/sensors.yaml --calib   # static
    python -m capture.orchestrator --config config/sensors.example.yaml --sim

The --sim path uses the Sim* drivers so you can exercise the whole loop on a
laptop with no hardware attached.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import signal
import time
from typing import Any

from . import recorder as rec
from .health import HealthMonitor
from .sensors import camera, gnss_ins, lidar
from .sensors.base import Sensor

_DRIVER_REGISTRIES = {
    "lidar": lidar.DRIVERS,
    "camera": camera.DRIVERS,
    "gnss_ins": gnss_ins.DRIVERS,
}


def _load_config(path: str) -> dict[str, Any]:
    import yaml  # pyyaml

    with open(path) as f:
        return yaml.safe_load(f)


def _build_sensors(cfg: dict[str, Any], force_sim: bool) -> list[Sensor]:
    """Instantiate every sensor in the config from its driver registry."""
    sensors: list[Sensor] = []

    def make(kind: str, spec: dict[str, Any]) -> Sensor:
        registry = _DRIVER_REGISTRIES[kind]
        name = "sim" if force_sim else spec["driver"]
        try:
            cls = registry[name]
        except KeyError:
            raise SystemExit(f"no {kind} driver '{name}'. Have: {sorted(registry)}")
        return cls(spec["id"], spec)

    for spec in cfg.get("lidar", []):
        sensors.append(make("lidar", spec))
    for spec in cfg.get("cameras", []):
        sensors.append(make("camera", spec))
    if "gnss_ins" in cfg:
        sensors.append(make("gnss_ins", cfg["gnss_ins"]))
    return sensors


def run(config_path: str, force_sim: bool = False, calib: bool = False) -> None:
    cfg = _load_config(config_path)
    storage = cfg.get("storage", {})
    sync = cfg.get("time_sync", {})

    drive_id = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    if calib:
        drive_id = "calib_" + drive_id

    monitor = HealthMonitor(
        max_skew_ms=float(sync.get("max_skew_ms", 5.0)),
        min_free_gb=float(storage.get("min_free_gb", 50)),
        storage_path=storage.get("path", "."),
    )

    sensors = _build_sensors(cfg, force_sim)
    recorder = rec.make_recorder(
        storage.get("backend", "raw"), storage.get("path", "./drives"), drive_id
    )

    stop = {"now": False}
    signal.signal(signal.SIGINT, lambda *_: stop.__setitem__("now", True))

    print(f"[orchestrator] drive '{drive_id}' — {len(sensors)} sensors, "
          f"backend={storage.get('backend', 'raw')}, sim={force_sim}")

    opened: list[Sensor] = []
    try:
        for s in sensors:
            s.open()
            opened.append(s)
            print(f"[orchestrator] opened {s.sensor_id} ({type(s).__name__})")
        recorder.open()

        next_report = time.monotonic() + 1.0
        while not stop["now"]:
            for s in opened:
                for sample in s.poll():
                    monitor.observe(sample)
                    recorder.write(sample)
            now = time.monotonic()
            if now >= next_report:
                report = monitor.report({s.sensor_id: s.health() for s in opened})
                flag = "OK " if report.ok else "!! "
                print(f"[health] {flag}skew={report.skew_ms:.1f}ms "
                      f"fix={report.gnss_fix} free={report.free_gb:.0f}GB"
                      + ("" if report.ok else "  " + "; ".join(report.warnings)))
                next_report = now + 1.0
            time.sleep(0.001)  # yield; real drivers block in poll or use queues
    finally:
        print("[orchestrator] stopping...")
        recorder.close()
        for s in reversed(opened):
            s.close()
        print("[orchestrator] done.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Vehicle capture orchestrator")
    ap.add_argument("--config", required=True, help="path to sensors.yaml")
    ap.add_argument("--sim", action="store_true", help="use Sim* drivers (no hardware)")
    ap.add_argument("--calib", action="store_true", help="tag drive as a calibration capture")
    args = ap.parse_args()
    run(args.config, force_sim=args.sim, calib=args.calib)


if __name__ == "__main__":
    main()
