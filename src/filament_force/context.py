"""Internal immutable window context. Optional future observations are unknown.
No new sampling, learning gates or motion inference are introduced.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class OperatingContext:
    tool: int
    eventtime: float
    extrusion_speed: float
    short_bead: bool
    layer: int | None = None
    z_height: float | None = None
    xy_speed: float | None = None
    xy_acceleration: float | None = None
    extrusion_acceleration: float | None = None
    corner_angle: float | None = None
    nozzle_temperature: float | None = None
