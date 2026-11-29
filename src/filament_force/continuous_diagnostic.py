"""Bounded continuous diagnosis evidence and cancellable motion contract.

No stock G1 fallback: a provider must implement continuous E motion and
bounded cancellation. The evidence collector never submits motion.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Callable, Protocol

from .band_detection import AnomalyKind
from .events import EventJournal
from .free_air import Diagnosis, Pulse
from .signal_core import Sample
from .strategies import DetectorSession


@dataclass(frozen=True)
class MotionRequest:
    speed: float
    max_extrusion: float
    deadline: float
    max_pending_mm: float

    def __post_init__(self) -> None:
        if not all(isfinite(v) and v > 0 for v in
                   (self.speed, self.max_extrusion, self.deadline, self.max_pending_mm)):
            raise ValueError("invalid continuous diagnostic motion bounds")
        if self.max_pending_mm > self.max_extrusion:
            raise ValueError("pending bound exceeds total extrusion")


class ContinuousMotionBackend(Protocol):
    """Version 1 contract, implemented by a separately qualified motion extra.

    run_continuous yields to the reactor; checks stop_requested before each
    submission and at least every 50 ms. It maintains continuous positive E
    motion, fixed XYZ, no retraction, and bounds ALL unexecuted E (including
    MCU motion) by max_pending_mm. It honours max_extrusion and host deadline.
    It returns only after motion drains, including upon cancellation/error.
    Neither ordinary G1 batching nor XYZ homing drip satisfies this contract.
    """
    api_version: int

    def run_continuous(self, request: MotionRequest,
                       stop_requested: Callable[[], bool]) -> None: ...


@dataclass
class ContinuousEvidence:
    session: DetectorSession
    speed: float
    start_position: float
    max_extrusion: float
    journal: EventJournal = field(default_factory=EventJournal)
    result: Diagnosis = Diagnosis.RUNNING
    windows: list[Pulse] = field(default_factory=list)
    last_timestamp: float | None = None
    last_position: float | None = None
    window_start: float | None = None
    window_distance: float = 0.0
    window_peak: float = 0.0
    extruded_mm: float = 0.0

    def stop(self) -> bool:
        return self.result is not Diagnosis.RUNNING

    def invalidate(self) -> None:
        if self.result is not Diagnosis.FORCE_LIMIT:
            self.result = Diagnosis.INCONCLUSIVE

    def note(self, sample: Sample, position: float) -> None:
        if not all(isfinite(x) for x in (sample.timestamp, sample.force, position)):
            self.invalidate()
            return
        # Continue protecting during the bounded drain after a provisional result.
        previous = self.last_timestamp
        self.last_timestamp = sample.timestamp
        self.journal.note(sample)
        if self.session.note_sample(sample):
            self.result = Diagnosis.FORCE_LIMIT
        if previous is not None and not 0 < sample.timestamp - previous <= self.session.max_sample_gap_s + 1e-9:
            self.invalidate()
            return
        last = self.start_position if self.last_position is None else self.last_position
        self.last_position = position
        de = position - last
        self.extruded_mm = position - self.start_position
        if de < -1e-6 or self.extruded_mm > self.max_extrusion + .01:
            self.invalidate()
            return
        if self.stop() or de <= 0:
            return
        if self.window_start is None:
            self.window_start = previous if previous is not None else sample.timestamp
        self.window_distance += de
        self.window_peak = max(self.window_peak, abs(sample.force - self.session.reference))
        completed = self.session.note_forward_e(de, self.speed, sample.timestamp)
        if completed is None:
            # Include the first sample after the accumulator has been started.
            # Subsequent samples are already captured by note_sample above.
            if self.session.accumulator.level_n == 0:
                self.session.accumulator.add_force(sample)
            return
        duration = sample.timestamp - self.window_start
        speed = self.window_distance / duration if duration > 0 else 0.
        completed = completed._replace(e_speed=speed, t_win=duration)
        peak = self.window_peak
        self.window_start = None
        self.window_distance = self.window_peak = 0.
        if not .8 * self.speed <= speed <= 1.2 * self.speed:
            self.invalidate()
            return
        decision = self.session.score_window(completed, sample.timestamp)
        self.windows.append(Pulse(completed.level, peak, completed.sample_count))
        self.journal.windows.append({
            "timestamp": sample.timestamp, "force_g": completed.level,
            "peak_g": peak, "e_speed_mm_s": speed, "sample_count": completed.sample_count,
            "max_sample_gap_s": completed.max_sample_gap_s, "duration_s": duration,
            "trusted": decision.trusted, "healthy": decision.healthy,
            "anomaly": decision.kind.value if decision.kind is not None else "unknown",
        })
        if decision.trip is AnomalyKind.HIGH:
            self.result = Diagnosis.RESTRICTION_SUSPECTED
        elif decision.trip is AnomalyKind.LOW:
            self.result = Diagnosis.LOW_FORCE
        elif self.session.compatible:
            self.result = Diagnosis.FLOW_COMPATIBLE
        elif not decision.trusted:
            self.invalidate()
