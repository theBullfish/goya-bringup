"""Offline processing pipeline.

Runs after a drive, where work can be slow, fallible, and re-run as many times as
needed: deskew lidar sweeps, apply calibration, synchronize streams, and export a
versioned ML dataset. Nothing here runs on the vehicle.
"""

__all__ = ["deskew", "export_dataset"]
