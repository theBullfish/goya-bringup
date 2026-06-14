"""On-vehicle capture package.

Runs while you drive: opens sensors, verifies they are synced and healthy,
records timestamped streams to disk, and surfaces problems in real time.

Keep this layer dumb and reliable. All smart, fallible processing belongs in
``pipeline/`` where it runs offline and can be re-run.
"""

__all__ = ["sensors", "orchestrator", "recorder", "health"]
