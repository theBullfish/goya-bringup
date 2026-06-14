"""Hardware-agnostic sensor abstractions.

``base.py`` defines the contract every sensor honors. Concrete drivers
(``lidar.py``, ``camera.py``, ``gnss_ins.py``) implement it for specific
hardware; their hardware-specific bodies are stubbed with TODOs so you can drop
in the vendor SDK you choose without reshaping the rest of the project.
"""

from .base import Sample, Sensor, SensorStatus

__all__ = ["Sample", "Sensor", "SensorStatus"]
