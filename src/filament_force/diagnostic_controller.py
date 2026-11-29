"""Existing supervised and automatic free-air diagnosis execution.
Host is the legacy Klippy adapter; no direct dependency on another controller.
"""
from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING
from . import force_model
from .diagnostic_policy import select_pulse
from .free_air import Diagnosis, FreeAirDiagnostic
from .recovery import RecoveryState
from .runtime_contract import CONFIRMED_JAM_ACTION as _CONFIRMED_JAM_ACTION

if TYPE_CHECKING:
    from .filament_force import FilamentForce
    from klippy.configfile import ConfigWrapper
    from klippy.gcode import GCodeCommand


def _diagnostic_ready(self: FilamentForce, generation: int) -> bool:
    if (
        generation != self._diag_generation
        or self.actions.print_stats_state() != "paused"
        or not self.actions.pending_recheck
        or self.actions.pending_reason != "jam"
        or self.actions.pending_tool != self.active_tool
        or self.suppress
        or self._extruder is None
    ):
        return False
    pause = self.printer.lookup_object("pause_resume", None)
    toolhead = self.printer.lookup_object("toolhead", None)
    if pause is None or toolhead is None:
        return False
    now = self.reactor.monotonic()
    if not pause.get_status(now).get("is_paused"):
        return False
    if toolhead.get_extruder() is not self._extruder:
        return False
    heater = self._extruder.get_heater()
    status = heater.get_status(now)
    temp = float(status.get("temperature", 0.0))
    target = float(status.get("target", 0.0))
    original = self.actions.pending_target
    return (
        bool(heater.can_extrude) and math.isfinite(temp)
        and math.isfinite(target) and math.isfinite(original)
        and original > 0 and target > 0
        and abs(target - original) <= 10.0 and abs(temp - original) <= 10.0
    )


def cmd_FILAMENT_FORCE_DIAGNOSE(self: FilamentForce, gcmd: GCodeCommand) -> None:
    expected = gcmd.get_int("GENERATION", self._diag_generation)
    recover = bool(gcmd.get_int("RECOVER", 0, minval=0, maxval=1))
    if expected != self._diag_generation:
        return
    if not self.diagnostic_enabled:
        raise gcmd.error("filament_force: free-air diagnosis disabled")
    if gcmd.get_int("CLEARANCE", 0, minval=0, maxval=1) != 1:
        raise gcmd.error("Confirm nozzle is parked safely in free air: CLEARANCE=1")
    if (
        self._diag.active or self._diag_attempted or self._triggering
        or self._spike.active or self._cal.active or self._load_cell is None
        or self._estimated_print_time is None
        or self._diag_trip_source not in ("band", "hard", "model_validation")
    ):
        raise gcmd.error("filament_force: diagnosis unavailable or already attempted")
    limit = min(self.diagnostic_limit, self.oh_shit_force)
    if not math.isfinite(limit) or not 0 < limit:
        raise gcmd.error("Configure a calibrated diagnostic_force_limit first")
    generation = self._diag_generation
    if not self._diagnostic_ready(generation):
        raise gcmd.error("Requires paused jam, same active tool and original hotend temperature")
    toolhead = self.printer.lookup_object("toolhead")
    if not self._client_attached:
        self._load_cell.add_client(self._force_client)
        self._client_attached = True
    self._diag_attempted = True
    self._recovery.state = RecoveryState.DIAGNOSING
    speed, pulse = select_pulse(self.diagnostic_speed, self.diagnostic_pulse,
                                match_speed=self.diagnostic_match_speed,
                                incident_speed=self._incident_speed)
    book = self._book_for(self.active_tool)
    ref = self._force_reference(book, force_model.speed_bin_index(speed, self.speed_bin_edges))
    bounds = ref.diagnostic_bounds(limit) if ref is not None else None
    low, high = (bounds if bounds is not None else
                 (self.diagnostic_low, self.diagnostic_high))
    diag_bin = force_model.speed_bin_index(speed, self.speed_bin_edges)
    incident_bin = force_model.speed_bin_index(self._incident_speed, self.speed_bin_edges)
    key = self.active_tool if self.active_tool >= 0 else -1
    matched = (
        bounds is not None and self._incident_speed > 0
        and (key, diag_bin) not in self._restored_bins
        and (key, -1) not in self._restored_bins
        and self._force_reference(book, incident_bin) is not None
        and (speed >= self._incident_speed
             or (diag_bin == incident_bin and speed >= 0.8 * self._incident_speed))
    )
    d = self._diag
    d.begin(limit)
    saved = False
    try:
        self.gcode.run_script_from_command("M400")
        self.gcode.run_script_from_command(
            "SAVE_GCODE_STATE NAME=_FF_DIAG_STATE\nM83"
        )
        saved = True
        start = self._estimated_print_time(self.reactor.monotonic())
        d.capture(start)
        self.reactor.pause(self.reactor.monotonic() + 0.8)
        end = self._estimated_print_time(self.reactor.monotonic())
        if not d.set_reference(start, end, self.diagnostic_baseline_span):
            raise gcmd.error("Unstable or missing idle force samples")
        for _ in range(self.diagnostic_count):
            if not d.active or d.limit_hit or not self._diagnostic_ready(generation):
                break
            start = toolhead.get_last_move_time()
            d.capture(start)
            self.gcode.run_script_from_command(
                f"G1 E{pulse:.3f} F{speed * 60:.3f}"
            )
            d.extruded_mm += pulse
            end = toolhead.get_last_move_time()
            self.gcode.run_script_from_command("M400")
            self.reactor.pause(self.reactor.monotonic() + 0.3)
            if not d.active or not self._diagnostic_ready(generation):
                break
            if d.limit_hit:
                break
            # Last nominal duration lies within the queued move, avoiding
            # any gap inserted by the toolhead when restarting from idle.
            start = max(start, end - pulse / speed)
            if not d.record_pulse(start, end):
                break
        if not d.active or not self._diagnostic_ready(generation):
            d.abort()
        else:
            d.finish(
                expected_pulses=self.diagnostic_count,
                low_g=low, high_g=high,
            )
    except Exception:
        d.abort()
        self._fail_recovery("diagnostic exception")
        logging.exception("filament_force free-air diagnosis failed")
        raise
    finally:
        try:
            if saved and generation == self._diag_generation and self.actions.print_stats_state() == "paused":
                self.gcode.run_script_from_command("RESTORE_GCODE_STATE NAME=_FF_DIAG_STATE MOVE=0")
        except Exception:
            d.abort()
            self._fail_recovery("diagnostic state restore failed")
            raise
        finally:
            self._window.reset()
            self._unlock_baseline()
            self._last_e_pos = None
            self._last_e_time = None
    means = ",".join(f"{p.mean_g:.1f}" for p in d.pulses) or "-"
    peaks = ",".join(f"{p.peak_g:.1f}" for p in d.pulses) or "-"
    contact_possible = (
        d.result is Diagnosis.FLOW_COMPATIBLE and self._diag_first_layer
    )
    msg = (
        f"filament_force free-air: {d.result.value}; mean_g={means}; "
        f"peak_g={peaks}; extruded_mm={d.extruded_mm:.2f}; "
        f"first_layer_contact_possible={int(contact_possible)}; "
        f"speed={speed:.3f}; reference_match={int(matched)}"
    )
    logging.info(msg)
    self.last_msg = msg
    gcmd.respond_info(msg)
    if generation != self._diag_generation:
        return
    if not self._diagnostic_ready(generation):
        self._fail_recovery("diagnostic context changed")
        return
    self._publish_event("diagnosis_result", result=d.result.value,
                        diagnostic_speed_mm_s=speed, reference_compatible=matched,
                        pulse_means_g=[p.mean_g for p in d.pulses],
                        pulse_peaks_g=[p.peak_g for p in d.pulses],
                        extruded_mm=d.extruded_mm)
    if d.result is Diagnosis.RESTRICTION_SUSPECTED:
        if self.event_enabled:
            self._publish_event(
                "jam_confirmed", result=d.result.value,
                window_event_id=self._incident_id,
                window=self._event_journal.incident_window(self._incident_id),
                diagnostic_speed_mm_s=speed,
                pulse_means_g=[p.mean_g for p in d.pulses],
                pulse_peaks_g=[p.peak_g for p in d.pulses])
        self._recovery.state = RecoveryState.CONFIRMED_JAM
        mean = max((p.mean_g for p in d.pulses), default=0.0)
        peak = max((p.peak_g for p in d.pulses), default=0.0)
        try:
            self.gcode.run_script_from_command(
                f"{_CONFIRMED_JAM_ACTION} TOOL={self.active_tool}"
                f" SOURCE={self._diag_trip_source} FORCE_G={self._incident_force:.3f}"
                f" DIAG_MEAN_G={mean:.3f} DIAG_PEAK_G={peak:.3f}"
                f" E_SPEED={speed:.3f} TARGET={self.actions.pending_target:.2f}"
                f" FIRST_LAYER={int(self._diag_first_layer)} RESULT={d.result.value}"
            )
        finally:
            if self.actions.in_print_job() and not self._jam_action_paused():
                self._ensure_fault_pause("confirmed jam")
    elif d.result is Diagnosis.FLOW_COMPATIBLE:
        self._recovery.state = RecoveryState.WAITING_RECOVERY
        if recover and matched:
            self._resume_after_diagnosis(generation)
    else:
        self._fail_recovery(d.result.value)


def cmd_FILAMENT_FORCE_DIAG_READY(self: FilamentForce, gcmd: GCodeCommand) -> None:
    if (self._recovery.state is not RecoveryState.PREPARING
        or not self._jam_action_paused()
        or gcmd.get_int("CLEARANCE", 0, minval=0, maxval=1) != 1):
        raise gcmd.error("Diagnostic clearance only accepted during paused preparation")
    self._recovery.clearance = True


def _auto_diagnose(self: FilamentForce, generation: int) -> None:
    deadline = self.reactor.monotonic() + 5.0
    while generation == self._diag_generation and self._recovery.state is RecoveryState.WAITING_DIAGNOSIS:
        if self._diagnostic_ready(generation):
            try:
                self.gcode.run_script(
                    f"FILAMENT_FORCE_DIAGNOSE CLEARANCE=1 GENERATION={generation} RECOVER=1"
                )
            except Exception:
                if generation == self._diag_generation:
                    self._fail_recovery("automatic diagnosis failed")
                logging.exception("filament_force auto diagnosis failed")
            return
        now = self.reactor.monotonic()
        if now >= deadline:
            self._fail_recovery("pause or diagnostic readiness timeout")
            return
        self.reactor.pause(min(now + 0.1, deadline))

