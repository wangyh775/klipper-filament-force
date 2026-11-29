"""Fault-local state independent of event delivery; event anchor is legacy telemetry."""
from dataclasses import dataclass


@dataclass
class IncidentContext:
    generation: int = 0
    local_generation: int | None = None
    event_id: str | None = None
    filename: str = ""
    speed: float = 0.0
    force: float = 0.0
    layer: int | None = None
    recoverable: bool = False

    def begin(self) -> None:
        self.local_generation = self.generation

    def end(self) -> None:
        self.local_generation = None
