"""Runtime health monitoring.

A bad drive should be visibly bad *while you're driving*, not discovered a week
later when you go to train on it. This watches the things that silently ruin ML
data: inter-sensor time skew, frame drops, GNSS fix quality, and disk headroom.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field

from .sensors.base import Sample, SensorStatus


@dataclass
class HealthReport:
    ok: bool
    skew_ms: float
    gnss_fix: str
    free_gb: float
    warnings: list[str] = field(default_factory=list)


class HealthMonitor:
    """Aggregates per-sample observations into a rolling health picture."""

    def __init__(self, max_skew_ms: float, min_free_gb: float, storage_path: str):
        self.max_skew_ms = max_skew_ms
        self.min_free_gb = min_free_gb
        self.storage_path = storage_path
        self._last_t_sync: dict[str, float] = {}
        self._gnss_fix: str = "no_fix"

    def observe(self, sample: Sample) -> None:
        """Record one sample's timing/quality for the next report."""
        self._last_t_sync[sample.sensor_id] = sample.t_sync
        if isinstance(sample.payload, dict) and "fix" in sample.payload:
            self._gnss_fix = sample.payload["fix"]

    def report(self, statuses: dict[str, SensorStatus]) -> HealthReport:
        """Summarize current health. Call at ~1 Hz from the orchestrator."""
        warnings: list[str] = []

        # Inter-sensor skew: spread of the most recent synced timestamps.
        skew_ms = 0.0
        if len(self._last_t_sync) >= 2:
            ts = list(self._last_t_sync.values())
            skew_ms = (max(ts) - min(ts)) * 1000.0
            if skew_ms > self.max_skew_ms:
                warnings.append(f"inter-sensor skew {skew_ms:.1f} ms > {self.max_skew_ms}")

        # GNSS fix quality — no fix means no valid PPS/time.
        if self._gnss_fix not in ("rtk_fixed", "rtk_float"):
            warnings.append(f"GNSS fix is '{self._gnss_fix}' (want rtk_fixed)")

        # Disk headroom.
        free_gb = shutil.disk_usage(self.storage_path).free / 1e9
        if free_gb < self.min_free_gb:
            warnings.append(f"low disk: {free_gb:.0f} GB < {self.min_free_gb} GB")

        # Any failed/degraded sensor.
        for sid, st in statuses.items():
            if st in (SensorStatus.FAILED, SensorStatus.DEGRADED):
                warnings.append(f"sensor '{sid}' is {st.value}")

        return HealthReport(
            ok=not warnings,
            skew_ms=skew_ms,
            gnss_fix=self._gnss_fix,
            free_gb=free_gb,
            warnings=warnings,
        )
