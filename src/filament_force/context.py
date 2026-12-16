"""Print-time layer boundaries and immutable detector context."""
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite


class LayerTimeline:
    """Map sensor time to the layer of the executed, rather than parsed, move."""

    def __init__(self) -> None:
        self._boundaries: deque[tuple[float, int | None]] = deque(maxlen=512)
        self._previous: int | None = None
        self._marked = False
        self._job = 0
        self.ignore_until = 0
        self.ignore_tool = -1

    def ignore_jam(self, layer: int | None, tool: int) -> bool:
        return (layer is not None and 1 <= layer <= self.ignore_until
                and tool == self.ignore_tool)

    def ignore_sample(self, print_time: float, tool: int) -> bool:
        if not self.ignore_until:
            return False
        layer = self.at(print_time)
        if layer is None or layer > self.ignore_until:
            self.ignore_until = 0
            return False
        return self.ignore_jam(layer, tool)

    def clear(self) -> None:
        self.ignore_until = 0
        self._job += 1
        self._previous = None
        self._marked = False
        self._boundaries.clear()

    def mark(self, layer: object, register: Callable[[Callable[[float], None]], None]) -> None:
        current = layer if type(layer) is int and layer > 0 else None
        if self._marked and current == self._previous:
            return
        # A queued move can be several seconds ahead of the force stream.
        if current is None or (
                self._previous is not None and current < self._previous):
            self.ignore_until = 0
        self._marked = True
        self._previous = current
        job = self._job

        def boundary(print_time: float) -> None:
            if job == self._job and isfinite(print_time):
                self._boundaries.append((print_time, current))

        register(boundary)

    @property
    def queued_layer(self) -> int | None:
        return self._previous

    def at(self, print_time: float) -> int | None:
        for boundary, layer in reversed(self._boundaries):
            if boundary <= print_time:
                return layer
        return None

    def window(self, start: float, end: float) -> int | None:
        layer = self.at(start)
        if layer == self.at(end) and not any(start < t <= end for t, _ in self._boundaries):
            return layer
        return None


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
    learning_allowed: bool = True
    ignore_jam: bool = False
