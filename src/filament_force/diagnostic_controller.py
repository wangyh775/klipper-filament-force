"""Existing supervised and automatic free-air diagnosis execution.
Host is the legacy Klippy adapter; no direct dependency on another controller.
"""
from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, cast
from . import force_model
from .diagnostic_policy import select_diagnostic_speed
from .continuous_diagnostic import ContinuousEvidence, run_native_extrusion, validate_extrusion
from .strategies import (DetectorSession, AbsoluteForceConfig, make_absolute,
                         make_speed_bin_source, make_statistical, WindowStrategyGroup)
from .signal_core import EWindowAccumulator
from .section_config import primary_statistical
from .events import EventJournal
from .free_air import Diagnosis, FreeAirDiagnostic
from .recovery import RecoveryState
from .runtime_contract import CONFIRMED_JAM_ACTION as _CONFIRMED_JAM_ACTION

if TYPE_CHECKING:
    from .filament_force import FilamentForce
    from klippy.gcode import GCodeCommand


def validate_diagnostic_move(self: FilamentForce, speed: float) -> float:
    # Round down to the G-code precision so the move stays within the qualified distance.
    distance = self.diagnostic_max_extrusion
    if math.isfinite(distance):
        distance = math.floor(distance * 1e6) / 1e6
    minimum_distance = self.detection_length * max(self.confirm_windows,
                                                  self.diagnostic_healthy_windows)
    validate_extrusion(distance, speed, self.diagnostic_timeout, minimum_distance)
    return distance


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


def _diagnosis_preflight_failed(self: FilamentForce, generation: int,
                                reason: str, detail: str) -> None:
    if generation != self._diag_generation:
        return
    self._diag.result = Diagnosis.INCONCLUSIVE
    self._fail_recovery(detail)
    self._publish_event("diagnosis_result", result=Diagnosis.INCONCLUSIVE.value, reason=reason)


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
        or not self.actions.pending_recheck or self.actions.pending_reason != "jam"
        or self.actions.print_stats_state() != "paused"
        or self._diag_trip_source not in ("band", "hard", "model_validation")
    ):
        raise gcmd.error("filament_force: diagnosis unavailable or already attempted")
    limit = self.oh_shit_force
    generation = self._diag_generation
    if not self._diagnostic_ready(generation):
        detail = "Requires paused jam, same active tool and original hotend temperature"
        _diagnosis_preflight_failed(self, generation, "diagnostic_context_unqualified", detail)
        raise gcmd.error(detail)
    reference = self._diag.reference
    if (reference is None or not math.isfinite(reference)
            or not self._force_ref_locked or self._force_ref != reference):
        detail = "filament_force: incident tare unavailable or changed; remains paused"
        _diagnosis_preflight_failed(self, generation, "diagnostic_tare_unqualified", detail)
        raise gcmd.error(detail)
    toolhead = cast(Any, self.printer.lookup_object("toolhead"))
    speed = select_diagnostic_speed(self.diagnostic_speed,
                                    match_speed=self.diagnostic_match_speed,
                                    incident_speed=self._incident_speed)
    # One finite native E move; the configured distance is the worst-case
    # remaining move after a force trip. Never infer a safe distance.
    try:
        distance = validate_diagnostic_move(self, speed)
    except ValueError as exc:
        _diagnosis_preflight_failed(self, generation, "diagnostic_distance_unqualified", str(exc))
        raise gcmd.error(str(exc))
    stats_config = primary_statistical(self)
    book = self._book_for(self.active_tool)
    key = self.active_tool if self.active_tool >= 0 else -1
    source = make_speed_bin_source(book, self.speed_bin_edges, self._restored_bins, key)
    diag_bin = force_model.speed_bin_index(speed, self.speed_bin_edges)
    incident_bin = force_model.speed_bin_index(self._incident_speed, self.speed_bin_edges)
    ref = self._force_reference(book, diag_bin)
    matched = (
        ref is not None and ref.diagnostic_bounds(limit) is not None
        and source.snapshot().trusted(speed)
        and source.snapshot().trusted(self._incident_speed)
        and self._force_reference(book, incident_bin) is not None
        and (speed >= self._incident_speed
             or (diag_bin == incident_bin and speed >= .8 * self._incident_speed))
    )
    try:
        if not self._client_attached:
            self._load_cell.add_client(self._force_client)
            self._client_attached = True
        self.gcode.run_script_from_command("M400")
        now = self.reactor.monotonic()
        queued, estimated, empty = toolhead.check_busy(now)
        position = tuple(toolhead.get_position())
        e_start = self._extruder_pos(now)
        if not empty or queued > estimated or e_start is None or not math.isfinite(e_start):
            raise RuntimeError("filament_force: diagnostic motion queue or E position unqualified")
        if not self._diagnostic_ready(generation):
            raise RuntimeError("filament_force: diagnostic context changed")
        age = self._sample_health.age(now)
        if age is None or age >= self.sensor_timeout_s:
            raise RuntimeError("filament_force: fresh sensor required")
    except Exception as exc:
        _diagnosis_preflight_failed(self, generation, "diagnostic_preflight_failed", str(exc))
        raise gcmd.error(str(exc))
    session = DetectorSession(reference,
        EWindowAccumulator(self.detection_length, self.rolling_window),
        make_absolute(AbsoluteForceConfig(limit, self.jam_dwell_s,
                                          self.window_max_sample_gap_s)),
        WindowStrategyGroup((make_statistical(
            source, stats_config, allow_learning=False,
            name=getattr(self, "statistical_strategy", "statistical_force")),)),
        key, self.window_min_samples, self.window_max_sample_gap_s,
        self.poll_interval + self.sample_max_age_s, self.diagnostic_healthy_windows,
        max_window_gap_s=stats_config.max_gap_s)
    deadline = now + self.diagnostic_timeout
    evidence = ContinuousEvidence(session, speed, e_start, distance,
        journal=EventJournal(self._event_journal.seconds, self._event_journal.max_points),
        start_print_time=self._estimated_print_time(now), generation=generation)
    d = self._diag
    d.begin(limit)
    d.reference = reference
    self._diag_attempted = True
    self._recovery.state = RecoveryState.DIAGNOSING
    self._continuous_diag = evidence

    def context_ready() -> bool:
        return d.active and self._diagnostic_ready(generation)

    def restore_ready() -> bool:
        return (generation == self._diag_generation and self._diag is d
                and self.actions.print_stats_state() == "paused"
                and bool(self.actions.pending_recheck)
                and self.actions.pending_tool == self.active_tool
                and toolhead.get_extruder() is self._extruder)

    def ready_to_submit() -> bool:
        current = self.reactor.monotonic()
        age = self._sample_health.age(current)
        return (context_ready() and current < deadline
                and age is not None and age < self.sensor_timeout_s
                and evidence.result is Diagnosis.RUNNING)

    try:
        # Context is rechecked before submission; force trips during the
        # native G1 are recorded but cannot revoke queued steps.
        if not ready_to_submit():
            raise RuntimeError("diagnostic context or sensor not ready")
        run_native_extrusion(self.gcode.run_script_from_command,
                             context_ready, distance, speed,
                             submit_ready=ready_to_submit, restore_ready=restore_ready)
        # Let buffered force samples covering the final motion arrive.
        self.reactor.pause(self.reactor.monotonic() + self.sample_max_age_s)
    except Exception:
        evidence.invalidate()
        logging.exception("filament_force native diagnostic motion failed")
    finally:
        try:
            now = self.reactor.monotonic()
            queued, estimated, empty = toolhead.check_busy(now)
            end_position = tuple(toolhead.get_position())
            actual_e = self._extruder_pos(now)
            if not empty or queued > estimated:
                evidence.invalidate()
                # Failure to drain is not an ordinary jam.
                cast(Any, self.printer).invoke_shutdown(
                    "filament_force: continuous diagnostic motion did not drain")
            elif (end_position[:3] != position[:3] or actual_e is None
                    or not math.isfinite(actual_e)
                    or abs(actual_e - e_start - distance) > .05
                    or abs(actual_e - e_start - evidence.extruded_mm) > .05):
                evidence.invalidate()
            age = self._sample_health.age(now)
            if (not context_ready() or now >= deadline or age is None
                    or age >= self.sensor_timeout_s):
                evidence.invalidate()
            end_e = actual_e if actual_e is not None else math.nan
            evidence.finalize(queued, end_e)
        except Exception:
            evidence.invalidate()
            logging.exception("filament_force could not verify diagnostic motion")
        finally:
            if self._continuous_diag is evidence:
                self._continuous_diag = None
            d.active = False
            d.result = evidence.result
            d.limit_hit = evidence.result is Diagnosis.FORCE_LIMIT
            d.extruded_mm = evidence.extruded_mm
            # Compatibility fields retain window means for old consumers and Z gate.
            d.pulses[:] = evidence.windows
            if generation == self._diag_generation:
                self._window.reset()
                self._last_e_pos = self._last_e_time = None
                self._jam_above_since = None
    if generation != self._diag_generation:
        return
    # No model writes or re-tare during the diagnosis.
    # A nominal speed match is not enough: every actual scored window must
    # also cover the triggering condition before authorizing auto-resume.
    matched = (matched and d.result is Diagnosis.FLOW_COMPATIBLE
               and bool(evidence.window_speeds)
               and all(
                   measured_speed >= self._incident_speed
                   or (force_model.speed_bin_index(measured_speed, self.speed_bin_edges) == incident_bin
                       and measured_speed >= .8 * self._incident_speed)
                   for measured_speed in evidence.window_speeds))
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
    context_valid = self._diagnostic_ready(generation)
    if not context_valid:
        evidence.invalidate()
        d.result = evidence.result
        matched = False
    self._publish_event("diagnosis_result", result=d.result.value,
                        diagnostic_speed_mm_s=speed, reference_compatible=matched,
                        pulse_means_g=[p.mean_g for p in d.pulses],
                        pulse_peaks_g=[p.peak_g for p in d.pulses],
                        extruded_mm=d.extruded_mm,
                        mode="continuous_gcode", commanded_extrusion_mm=distance,
                        immediate_cancel_supported=False, window_means_g=[p.mean_g for p in d.pulses],
                        window_peaks_g=[p.peak_g for p in d.pulses],
                        diagnostic_window=evidence.journal.trace(reference))
    if not context_valid:
        self._fail_recovery("diagnostic context changed")
        return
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
                if (generation == self._diag_generation
                        and self._recovery.state is not RecoveryState.FAILED):
                    self._fail_recovery("automatic diagnosis failed")
                logging.exception("filament_force auto diagnosis failed")
            return
        now = self.reactor.monotonic()
        if now >= deadline:
            self._fail_recovery("pause or diagnostic readiness timeout")
            return
        self.reactor.pause(min(now + 0.1, deadline))

