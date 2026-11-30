"""Apply and verify an in-print Z correction on the existing motion timeline."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from math import isfinite
from typing import TYPE_CHECKING, Any, cast

from .band_detection import TripKind
from .recovery import RecoveryState
from .z_strategy import ZAdjustment, select_step
from .z_transaction import commit_correction

if TYPE_CHECKING:
    from .filament_force import FilamentForce


@dataclass(frozen=True)
class TripObservation:
    print_time: float | None
    layer: int | None
    speed: float
    expected_g: float | None = None


@dataclass(frozen=True)
class QueuedTrip:
    kind: TripKind
    detail: str
    source: str
    force_g: float
    observation: TripObservation | None
    generation: int

    @property
    def priority(self) -> int:
        if self.source == "hard":
            return 2
        return int(self.kind is TripKind.RUNOUT)


@dataclass(frozen=True)
class PendingCorrection:
    trip: QueuedTrip
    tool: int
    until_print_time: float
    deadline: float
    step: float


def queue_trip(self: FilamentForce, kind: TripKind, detail: str, *, source: str,
               force_g: float, observation: TripObservation | None = None) -> None:
    generation = self._diag_generation
    trip = QueuedTrip(kind, detail, source, force_g, observation, generation)
    previous = getattr(self, "_queued_trip", None)
    if previous is not None and previous.generation == generation:
        if trip.priority > previous.priority:
            self._queued_trip = trip
        return
    self._queued_trip = trip

    def dispatch(_eventtime: float) -> None:
        selected = self._queued_trip
        if selected is None or selected.generation != generation:
            return
        self._queued_trip = None
        if selected.observation is None:
            self._trip(selected.kind, selected.detail, source=selected.source,
                       force_g=selected.force_g, expected_generation=generation)
            return
        self._trip(selected.kind, selected.detail, source=selected.source,
                   force_g=selected.force_g, expected_generation=generation,
                   observation=selected.observation)

    self.reactor.register_callback(dispatch)


def try_online_z(self: FilamentForce, trip: QueuedTrip) -> bool:
    """Called with the G-code mutex. True means this trip was handled."""
    observation = trip.observation
    if (trip.kind is not TripKind.JAM or trip.source not in ("hard", "band")
            or observation is None):
        return False
    pending = self._online_z
    cutoff = self._online_z_after
    if pending is not None or (cutoff is not None and observation.print_time is not None
                              and observation.print_time <= cutoff):
        # Repeated evidence from the same pre-move gap must not stack adjustments.
        return True
    ctl = self.first_layer
    owned = self._z_ownership
    layer = observation.layer
    queued_layer = self._layers.queued_layer
    if (not ctl.enabled or not self.enabled or self.suppress or not self.actions.is_printing()
            or not self._force_ref_locked or observation.print_time is None
            or self._recovery.state is not RecoveryState.MONITORING
            or owned.cleanup_pending or ctl.adjustments >= ctl.max_adjustments
            or layer is None or queued_layer is None
            or not 1 <= layer <= self.z_adjust_first_layers
            or not 1 <= queued_layer <= self.z_adjust_first_layers
            or not isfinite(trip.force_g) or trip.force_g <= 0):
        return False
    now = self.reactor.monotonic()
    if ctl.last_adjusted_at is not None and now - ctl.last_adjusted_at < ctl.cooldown_s:
        return False
    strategy = "fixed" if trip.source == "hard" else self.z_adjust_statistical_strategy
    step = select_step(strategy, ZAdjustment(ctl.step_mm, trip.force_g,
        observation.expected_g, self.z_adjust_force_slope_g_per_mm),
        self.first_layer_z_max_total - owned.applied_mm)
    if step is None:
        return False
    toolhead = cast(Any, self.printer.lookup_object("toolhead", None))
    clock = self._estimated_print_time
    if toolhead is None or clock is None:
        return False
    try:
        z, homed = self._first_layer_z_position()
        origin = self._current_z_origin()
        status = toolhead.get_status(now)
        # Klipper reports G-code Z ahead of execution. Check the queue insertion
        # point and the physical destination in addition to the triggering layer.
        physical_z = float(toolhead.get_position()[2])
        maximum = float(status["axis_maximum"].z)
        if (not homed or z is None or not isfinite(z) or not 0 <= z <= ctl.max_height_mm + 1e-6
                or origin is None or not isfinite(physical_z)
                or not isfinite(maximum) or physical_z + step > maximum):
            return False
        if toolhead.get_extruder() is not self._extruder:
            return False
        owned.stage(origin, origin + step, step)
        self.gcode.run_script_from_command(
            f"SET_GCODE_OFFSET Z_ADJUST={step:.6f} MOVE=1 MOVE_SPEED={ctl.move_speed:.6f}")
        end = float(toolhead.get_last_move_time())
        if not isfinite(end) or not owned.matches_expected(self._current_z_origin()):
            raise RuntimeError("online Z command not acknowledged")
        pending = PendingCorrection(trip, self.active_tool, end,
                                    now + min(5.0, self.recovery_verify_timeout), step)
        self._online_z = pending
        self.reactor.register_callback(lambda _time: _finish_online_z(self, pending))
        return True
    except Exception:
        if owned.staged_step:
            # Motion or coordinates may already have changed when a command raises.
            owned.mark_uncertain()
        logging.exception("filament_force online Z correction could not be applied")
        return False


def _finish_online_z(self: FilamentForce, pending: PendingCorrection) -> None:
    clock = self._estimated_print_time
    if clock is None:
        return
    while self._online_z is pending:
        now = self.reactor.monotonic()
        if now >= pending.deadline or clock(now) >= pending.until_print_time:
            break
        self.reactor.pause(min(now + .05, pending.deadline))
    with self.gcode.get_mutex():
        if self._online_z is not pending:
            return
        self._online_z = None
        trip = pending.trip
        try:
            if (trip.generation != self._diag_generation or pending.tool != self.active_tool
                    or clock(self.reactor.monotonic()) < pending.until_print_time):
                raise RuntimeError("online Z motion not confirmed in the original job")
            commit_correction(self._z_ownership, self.first_layer, self._current_z_origin,
                              self.reactor.monotonic)
        except Exception:
            self._z_ownership.mark_uncertain()
            logging.exception("filament_force online Z correction needs reconciliation")
            if trip.generation == self._diag_generation and self.actions.is_printing():
                self._handle_trip(trip.kind, trip.detail, trip.source, trip.force_g,
                                  observation=trip.observation)
            return
        self._online_z_after = pending.until_print_time
        self._online_z_healthy = 0
        self._window.reset()
        self._last_e_pos = self._last_e_time = None
        self._last_force_sample_time = None
        self._jam_above_since = None
        self._primary_absolute.reset()
        book = self._book_for(self.active_tool)
        book.jam_confirmation.reset()
        book.last_high_band = None
        strategy = self._primary_statistical.get(self.active_tool)
        if strategy is not None:
            strategy.reset()
        self._publish_event("z_adjusted", step_mm=pending.step,
                            total_mm=self.first_layer.applied_mm, source=trip.source,
                            force_g=trip.force_g,
                            layer=trip.observation.layer if trip.observation is not None else None)
