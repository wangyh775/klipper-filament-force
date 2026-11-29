"""Explicit hot, stationary software tare before the first print layer."""
from __future__ import annotations

from math import isfinite
from typing import TYPE_CHECKING, Any, cast

from .recovery import RecoveryState
from .tare import TareCapture

if TYPE_CHECKING:
    from .filament_force import FilamentForce
    from klippy.gcode import GCodeCommand


def cmd_FILAMENT_FORCE_TARE(self: FilamentForce, gcmd: GCodeCommand) -> None:
    if gcmd.get_int("CONFIRM", 0, minval=0, maxval=1) != 1:
        raise gcmd.error("Confirm hot nozzle is safely floating, unloaded: CONFIRM=1")
    if (self.actions.pending_recheck or self._pause_context.owned
            or self._recovery.state is not RecoveryState.MONITORING
            or self._diag.active or self._cal.active or self._spike.active
            or self._tare_capture is not None or self._explicit_tare
            or self.actions.print_stats_state() == "paused"):
        raise gcmd.error("filament_force: tare refused during fault, pause or existing tare")
    if self._load_cell is None or self._extruder is None or self._estimated_print_time is None:
        raise gcmd.error("filament_force: sensor or extruder not ready")
    if self.actions.is_printing():
        stats = self.printer.lookup_object("print_stats")
        info = stats.get_status(self.reactor.monotonic()).get("info") or {}
        if info.get("current_layer") not in (None, 0) or self._seen_forward_e:
            raise gcmd.error("filament_force: tare must precede effective printing extrusion")
    heater = self._extruder.get_heater()
    def hot() -> bool:
        status = heater.get_status(self.reactor.monotonic())
        target = float(status.get("target", 0.0))
        actual = float(status.get("temperature", 0.0))
        return bool(heater.can_extrude and isfinite(target) and isfinite(actual)
                    and target > 0 and abs(actual - target) <= 10.0)
    if not hot():
        raise gcmd.error("filament_force: wait for stable printing temperature")
    self.gcode.run_script_from_command("M400")
    th = cast(Any, self.printer.lookup_object("toolhead"))
    now = self.reactor.monotonic()
    queued, estimated, empty = th.check_busy(now)
    if not empty or queued > estimated:
        raise gcmd.error("filament_force: motion queue not drained")
    position = tuple(th.get_position())
    e_start = self._extruder_pos(now)
    generation = self._diag_generation
    if e_start is None:
        raise gcmd.error("filament_force: E position unavailable")
    clock = self._estimated_print_time
    start = clock(now)
    capture = TareCapture(start, start + self.tare_duration,
                          self.baseline_max_span_g, self.window_max_sample_gap_s)
    if not self._client_attached:
        self._load_cell.add_client(self._force_client)
        self._client_attached = True
    self._tare_capture = capture
    try:
        self.reactor.pause(now + self.tare_duration + 0.25)
        now = self.reactor.monotonic()
        later, estimated, empty = th.check_busy(now)
        if (generation != self._diag_generation or self.actions.pending_recheck
                or self._recovery.state is not RecoveryState.MONITORING
                or not hot() or not empty or later > estimated or later != queued
                or tuple(th.get_position()) != position or self._extruder_pos(now) != e_start):
            raise gcmd.error("filament_force: tare context or motion changed")
        reference = capture.finish()
        if reference is None:
            raise gcmd.error("filament_force: unstable or incomplete tare samples")
        self._unlock_baseline()
        self._window.reset()
        self._last_e_pos = None
        self._last_e_time = None
        self._force_ref = reference
        self._force_ref_locked = True
        self._explicit_tare = True
        gcmd.respond_info(f"filament_force: software tare locked {reference:.1f}g; samples={len(capture.samples)}")
    finally:
        self._tare_capture = None
