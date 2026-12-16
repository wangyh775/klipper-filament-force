"""Qualified hot tare and the print extrusion guard."""
from __future__ import annotations

import os
import re
from math import isfinite
from typing import TYPE_CHECKING, Any, cast

from .recovery import RecoveryState
from .tare import TareCapture

if TYPE_CHECKING:
    from .filament_force import FilamentForce
    from klippy.gcode import GCodeCommand


def _sync_tare_job(self: FilamentForce, *_args: object) -> None:
    stats = cast(Any, self.printer.lookup_object("print_stats", None))
    # Both hosts keep print_start_time across PAUSE/RESUME and reset it on
    # completion. Include it so back-to-back prints of the same file differ.
    started = getattr(stats, "print_start_time", None)
    job = (str(stats.filename), float(started)) if isinstance(started, (float, int)) else None
    if job == self._tare_job:
        return
    if self._tare_job is not None:
        # Fallback on hosts without the native print_stats lifecycle events.
        self._handle_job_reset()
    else:
        self._unlock_baseline()
        self._window.reset()
        self._last_e_pos = self._last_e_time = None
    self._tare_job = job


def _sd_total(sd: Any) -> int | None:
    # Never seek the live virtual SD reader, which may already have read ahead.
    try:
        header = getattr(os, "pread")(sd.current_file.fileno(), 4096, 0)
    except (AttributeError, OSError, ValueError, TypeError):
        return None
    match = re.search(rb"(?im)^;[ \t]*total layer number:[ \t]*([1-9][0-9]{0,6})[ \t]*\r?$",
                      header)
    return int(match[1]) if match else None


def cmd_FILAMENT_FORCE_PREFLIGHT(self: FilamentForce, gcmd: GCodeCommand) -> None:
    """Run synchronously before blocking heater waits, without moving or taring."""
    self._sync_tare_job()
    if (not self.enabled or self._load_cell is None or self._estimated_print_time is None
            or self._force_ref_locked or self._seen_forward_e or self.suppress
            or self.actions.pending_recheck or self._protection_queued
            or self._diag.active or self._spike.active or self._cal.active
            or self.actions.print_stats_state() == "paused"):
        raise gcmd.error("filament_force: preflight requires enabled, idle or pre-tare monitor")
    job = self._tare_job
    generation = self._diag_generation
    self._preflight_active = True
    try:
        _wait_for_fresh_batch(self, gcmd, job, generation)
    finally:
        self._preflight_active = False
    stats = self.printer.lookup_object("print_stats", None)
    total = getattr(stats, "info_total_layer", None)
    if job is not None and not total:
        total = _sd_total(self.printer.lookup_object("virtual_sdcard", None))
        if total:
            self.gcode.run_script_from_command(f"SET_PRINT_STATS_INFO TOTAL_LAYER={total}")
        else:
            gcmd.respond_info("filament_force: no layer count in header; provide TOTAL_LAYER in slicer")
    gcmd.respond_info(f"filament_force: fresh load cell data; total_layer={total or 'unknown'}")


def _wait_for_fresh_batch(self: FilamentForce, gcmd: GCodeCommand,
                          job: tuple[str, float] | None, generation: int) -> None:
    assert self._load_cell is not None and self._estimated_print_time is not None
    if not self._client_attached:
        self._load_cell.add_client(self._force_client)
        self._client_attached = True
    start = self.reactor.monotonic()
    first = self._estimated_print_time(start)
    deadline = start + min(1.0, self.sensor_timeout_s * 0.75)
    now = start
    while True:
        self._sync_tare_job()
        if (self._tare_job != job or generation != self._diag_generation
                or self._protection_queued or not self.enabled):
            raise gcmd.error("filament_force: preflight context changed")
        last = self._sample_health.last_mcu
        received = self._sample_health.last_host
        if last is not None and last > first and received is not None and received > start:
            break
        if now >= deadline:
            raise gcmd.error("filament_force: no new load cell samples during preflight; "
                             "check the sensor stream before restarting the job")
        self.reactor.pause(min(deadline, now + 0.05))
        now = self.reactor.monotonic()


class PrintExtrusionGuard:
    """Chain after the configured move transform and guard positive print E."""
    def __init__(self, host: FilamentForce) -> None:
        self.host = host
        self.stats = cast(Any, host.printer.lookup_object("print_stats"))
        self.toolhead = cast(Any, host.printer.lookup_object("toolhead", None))
        move = cast(Any, host.printer.lookup_object("gcode_move"))
        self.downstream = move.set_move_transform(self, force=True)

    def get_position(self) -> list[float]:
        return self.downstream.get_position()

    def move(self, position: list[float], speed: float) -> None:
        host = self.host
        if (host.enabled and self.stats.state == "printing" and not host.suppress
                and not (host._cal.active or host._spike.active or host._diag.active)):
            host._sync_tare_job()
            if ((not host._force_ref_locked or not host._seen_forward_e)
                    and position[3] > self.get_position()[3] + 1e-9):
                if not host._force_ref_locked:
                    raise host.gcode.error(
                        "filament_force: print requires a qualified tare before extrusion; "
                        "call FILAMENT_FORCE_TARE CONFIRM=1 from PRINT_START")
                age = host._sample_health.age(host.reactor.monotonic())
                if age is None or age >= host.sensor_timeout_s or host._protection_queued:
                    raise host.gcode.error("filament_force: fresh force samples required before extrusion")
                host._seen_forward_e = True
            layers = getattr(host, "_layers", None)
            register = getattr(self.toolhead, "register_lookahead_callback", None)
            if layers is not None and register is not None:
                layers.mark(self.stats.info_current_layer, register)
        self.downstream.move(position, speed)


def cmd_FILAMENT_FORCE_TARE(self: FilamentForce, gcmd: GCodeCommand) -> None:
    self._sync_tare_job()
    if gcmd.get_int("CONFIRM", 0, minval=0, maxval=1) != 1:
        raise gcmd.error("Confirm hot nozzle is safely floating, unloaded: CONFIRM=1")
    check = bool(gcmd.get_int("CHECK", 0, minval=0, maxval=1))
    if (self.actions.pending_recheck or self._pause_context.owned
            or self._recovery.state is not RecoveryState.MONITORING
            or self._diag.active or self._cal.active or self._spike.active or self.suppress
            or self._tare_capture is not None or self.actions.print_stats_state() == "paused"):
        raise gcmd.error("filament_force: tare refused during fault, pause or suppression")
    if self._force_ref_locked or self._seen_forward_e:
        raise gcmd.error("filament_force: tare must precede effective print extrusion for this tool")
    if not check and self.tare_reference_g is None:
        raise gcmd.error("filament_force: configure tare_reference_g from a known unloaded hot CHECK=1")
    if self._load_cell is None or self._extruder is None or self._estimated_print_time is None:
        raise gcmd.error("filament_force: sensor or extruder not ready")
    heater = self._extruder.get_heater()

    def hot_target() -> float | None:
        status = heater.get_status(self.reactor.monotonic())
        target = float(status.get("target", 0.0))
        actual = float(status.get("temperature", 0.0))
        if (heater.can_extrude and isfinite(target) and isfinite(actual)
                and target > 0 and abs(actual - target) <= 10.0):
            return target
        return None

    target = hot_target()
    if target is None:
        raise gcmd.error("filament_force: wait for stable printing temperature")
    self.gcode.run_script_from_command("M400")
    th = cast(Any, self.printer.lookup_object("toolhead"))
    now = self.reactor.monotonic()
    queued, estimated, empty = th.check_busy(now)
    if not empty or queued > estimated or th.get_extruder() is not self._extruder:
        raise gcmd.error("filament_force: motion queue or active extruder unqualified")
    position = tuple(th.get_position())
    e_start = self._extruder_pos(now)
    generation = self._diag_generation
    job = self._tare_job
    if e_start is None or not isfinite(e_start) or hot_target() != target:
        raise gcmd.error("filament_force: tare position or temperature unqualified")
    start = self._estimated_print_time(now)
    capture = TareCapture(start, start + self.tare_duration,
                          self.baseline_max_span_g, self.window_max_sample_gap_s)
    self._tare_capture = capture
    try:
        if not self._client_attached:
            self._load_cell.add_client(self._force_client)
            self._client_attached = True
        self.reactor.pause(now + self.tare_duration + 0.25)
        now = self.reactor.monotonic()
        self._sync_tare_job()
        later, estimated, empty = th.check_busy(now)
        if (generation != self._diag_generation or self._tare_job != job
                or self.actions.pending_recheck or self.actions.print_stats_state() == "paused"
                or self.suppress or self._recovery.state is not RecoveryState.MONITORING
                or hot_target() != target or not empty or later > estimated or later != queued
                or th.get_extruder() is not self._extruder
                or tuple(th.get_position()) != position or self._extruder_pos(now) != e_start):
            raise gcmd.error("filament_force: tare context, temperature or motion changed")
        reference = capture.finish()
        if reference is None:
            raise gcmd.error("filament_force: unstable or incomplete tare samples")
        if check:
            gcmd.respond_info(f"filament_force: measured unloaded reference {reference:.3f}g (CHECK=1)")
            return
        expected = self.tare_reference_g
        if expected is None or abs(reference - expected) > self.tare_reference_tolerance_g:
            raise gcmd.error("filament_force: force outside the calibrated unloaded tare range")
        self._unlock_baseline()
        self._window.reset()
        self._last_e_pos = self._last_e_time = None
        self._force_ref = reference
        self._force_ref_locked = True
        if job is not None and self.enabled:
            self._arm()
        gcmd.respond_info(f"filament_force: software tare locked {reference:.1f}g; samples={len(capture.samples)}")
    finally:
        self._tare_capture = None
