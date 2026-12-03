"""Continuous evidence and a finite native G-code extrusion transaction."""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Callable

from .band_detection import AnomalyKind
from .events import EventJournal
from .free_air import Diagnosis, Pulse
from .signal_core import Sample, WindowLevel
from .strategies import DetectorSession, WindowDecision


def validate_extrusion(distance: float, speed: float, timeout: float,
                       minimum_distance: float) -> None:
    """Reject unqualified or insufficient native moves before submitting G1."""
    if not all(isfinite(x) and x > 0 for x in
               (distance, speed, timeout, minimum_distance)):
        raise ValueError("diagnostic extrusion_distance, speed, timeout and required distance "
                         "must be finite and positive")
    if distance < minimum_distance:
        raise ValueError("diagnostic distance insufficient for confirmation windows")
    # Nominal duration is a lower bound; allow time for setup and sample delivery.
    if distance / speed + 1.0 >= timeout:
        raise ValueError("diagnostic timeout shorter than nominal move budget")


def run_native_extrusion(run: Callable[[str], None], ready: Callable[[], bool],
                         distance: float, speed: float, *,
                         submit_ready: Callable[[], bool] | None = None,
                         restore_ready: Callable[[], bool] | None = None) -> None:
    """One finite native G1, not cancellable by PAUSE; caller owns safety bounds.

    Always drain before restoring the logical E coordinate/override state.
    A lost context or failed restore is an error, never a recovery permission.
    """
    if not ready():
        raise RuntimeError("diagnostic context not ready")
    run("SAVE_GCODE_STATE NAME=_FF_DIAG_STATE")
    try:
        run("M83\nM220 S100\nM221 S100")
        if not ready() or (submit_ready is not None and not submit_ready()):
            raise RuntimeError("diagnostic context changed before G1")
        run(f"G1 E{distance:.6f} F{speed * 60:.6f}")
    finally:
        # A G1 may enqueue motion before raising; always attempt to drain.
        run("M400")
        if restore_ready is None:
            if not ready():
                raise RuntimeError("diagnostic context changed after G1")
            run("RESTORE_GCODE_STATE NAME=_FF_DIAG_STATE MOVE=0")
        else:
            # Temperature/force failure must not leave M83 or overrides
            # installed, but never restore state into a different job/tool.
            if not restore_ready():
                raise RuntimeError("diagnostic state ownership lost after G1")
            run("RESTORE_GCODE_STATE NAME=_FF_DIAG_STATE MOVE=0")
            if not ready():
                raise RuntimeError("diagnostic context changed after G1")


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
    start_print_time: float | None = None
    generation: int | None = None
    limit_reported: bool = False
    last_motion_timestamp: float | None = None
    window_speeds: list[float] = field(default_factory=list)
    finalized: bool = False

    def finalize(self, end_print_time: float, end_position: float) -> Diagnosis:
        if self.finalized:
            return self.result
        self.finalized = True
        if self.result not in (Diagnosis.RUNNING, Diagnosis.FLOW_COMPATIBLE):
            return self.result
        if (self.result is not Diagnosis.FLOW_COMPATIBLE or not isfinite(end_print_time)
                or not isfinite(end_position)
                or self.last_timestamp is None or self.last_timestamp < end_print_time
                or self.last_position is None or abs(self.last_position - end_position) > 1e-6):
            self.invalidate()
            return self.result
        if self.window_distance > 1e-6:
            tail = self.session.accumulator.window_level()
            assert self.last_motion_timestamp is not None
            decision = self._score(tail, self.last_motion_timestamp, partial=True)
            if not decision.healthy:
                self.invalidate()
        return self.result

    def invalidate(self) -> None:
        if self.result is not Diagnosis.FORCE_LIMIT:
            self.result = Diagnosis.INCONCLUSIVE

    def note(self, sample: Sample, position: float) -> None:
        if self.finalized:
            return
        if not all(isfinite(x) for x in (sample.timestamp, sample.force)):
            self.invalidate()
            return
        if self.start_print_time is not None and sample.timestamp < self.start_print_time:
            return
        # Continue protecting during the bounded drain after a provisional result.
        previous = self.last_timestamp
        self.last_timestamp = sample.timestamp
        self.journal.note(sample)
        last = self.start_position if self.last_position is None else self.last_position
        de = position - last
        if self.session.note_sample(sample, moving=isfinite(de) and de > 0):
            self.result = Diagnosis.FORCE_LIMIT
        if previous is not None and not 0 < sample.timestamp - previous <= self.session.max_sample_gap_s + 1e-9:
            self.invalidate()
            return
        # Protection is independent of the E history lookup; an unavailable
        # position invalidates scoring, but must not mask a force trip.
        if not isfinite(position):
            self.invalidate()
            return
        self.last_position = position
        self.extruded_mm = position - self.start_position
        if ((previous is None and abs(de) > 1e-6)
                or de < -1e-6 or self.extruded_mm > self.max_extrusion + .01):
            self.invalidate()
            return
        if self.result not in (Diagnosis.RUNNING, Diagnosis.FLOW_COMPATIBLE) or de <= 0:
            return
        if self.window_start is None:
            self.window_start = previous if previous is not None else sample.timestamp
        self.last_motion_timestamp = sample.timestamp
        self.window_distance += de
        self.window_peak = max(self.window_peak, abs(sample.force - self.session.reference))
        completed = self.session.note_forward_e(de, self.speed, sample.timestamp)
        if completed is None:
            # Include the first sample after the accumulator has been started.
            # Subsequent samples are already captured by note_sample above.
            if self.session.accumulator.level_n == 0:
                self.session.accumulator.add_force(sample)
            return
        decision = self._score(completed, sample.timestamp)
        self.window_start = None
        self.window_distance = self.window_peak = 0.
        if decision.trip is AnomalyKind.HIGH:
            self.result = Diagnosis.RESTRICTION_SUSPECTED
        elif decision.trip is AnomalyKind.LOW:
            self.result = Diagnosis.LOW_FORCE
        elif not decision.trusted:
            self.invalidate()
        elif self.session.compatible:
            self.result = Diagnosis.FLOW_COMPATIBLE
        else:
            # A later anomalous complete window revokes provisional health.
            self.result = Diagnosis.RUNNING

    def _score(self, window: WindowLevel | None, timestamp: float, *,
               partial: bool = False) -> WindowDecision:
        if window is None or self.window_start is None:
            return WindowDecision()
        duration = timestamp - self.window_start
        speed = self.window_distance / duration if duration > 0 else 0.
        if not .8 * self.speed <= speed <= 1.2 * self.speed:
            return WindowDecision()
        window = window._replace(e_speed=speed, t_win=duration)
        decision = self.session.score_window(window, timestamp)
        self.window_speeds.append(speed)
        if not partial:
            self.windows.append(Pulse(window.level, self.window_peak, window.sample_count))
        self.journal.windows.append({
            "timestamp": timestamp, "force_g": window.level,
            "peak_g": self.window_peak, "e_speed_mm_s": speed, "sample_count": window.sample_count,
            "max_sample_gap_s": window.max_sample_gap_s, "duration_s": duration,
            "trusted": decision.trusted, "healthy": decision.healthy, "partial": partial,
            "anomaly": decision.kind.value if decision.kind is not None else "unknown",
        })
        return decision
