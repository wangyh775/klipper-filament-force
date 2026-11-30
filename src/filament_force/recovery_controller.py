"""Existing recovery execution, verification and Z ownership transactions.
Host is the legacy Klippy adapter; no direct dependency on another controller.
"""
from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, cast
from . import force_model
from .band_detection import AnomalyKind, score_level
from .detection_pipeline import ToolForceBook
from .band_detection import TripKind
from .free_air import FreeAirDiagnostic
from .pause import MonitorTemplate
from .recovery import ForceReference, RecoveryState
from .z_transaction import prepare_correction, stage_correction, commit_correction, reconcile_correction

if TYPE_CHECKING:
    from .filament_force import FilamentForce
    from klippy.gcode import GCodeCommand


def _undo_recovery_z(self: FilamentForce, generation: int) -> None:
    # Do not delete ownership until the physical coordinate origin is verified.
    with self.gcode.get_mutex():
        if generation != self._diag_generation:
            return  # the newer reset owns the cleanup callback
        owned = self._z_ownership
        if not owned.cleanup_pending:
            return
        try:
            if self.actions.in_print_job():
                raise ValueError("another print started")
            actual = self._current_z_origin()
            target = owned.cleanup_target(actual)
            self.gcode.run_script_from_command(
                f"SET_GCODE_OFFSET Z_ADJUST={-owned.applied_mm:.6f} MOVE=0"
            )
            if generation != self._diag_generation or self.actions.in_print_job():
                raise ValueError("job changed during cleanup")
            owned.confirm_cleanup(self._current_z_origin(), target)
        except Exception:
            owned.mark_uncertain()
            logging.exception("filament_force Z cleanup requires inspection")
            self.gcode.respond_info(
                "filament_force: verify previous job's Z offset manually; "
                "after reconciliation at idle use FILAMENT_FORCE_Z_ACK CONFIRM=1"
            )


def cmd_FILAMENT_FORCE_Z_ACK(self: FilamentForce, gcmd: GCodeCommand) -> None:
    if self.actions.in_print_job() or self._diag.active or self._resume_capture is not None:
        raise gcmd.error("filament_force: Z acknowledgement requires idle printer")
    if gcmd.get_int("CONFIRM", 0, minval=0, maxval=1) != 1:
        raise gcmd.error("Verify and reconcile physical Z offset first; CONFIRM=1")
    if not self._z_ownership.cleanup_pending:
        raise gcmd.error("filament_force: no pending Z ownership reconciliation")
    self.gcode.run_script_from_command("M400")
    if self.actions.in_print_job() or self._current_z_origin() is None:
        raise gcmd.error("filament_force: cannot confirm idle coordinate state")
    try:
        self._z_ownership.clear()
    except Exception as exc:
        raise gcmd.error(f"filament_force: Z acknowledgement persistence failed: {exc}")
    gcmd.respond_info("filament_force: manual Z reconciliation acknowledged; no offset applied")


def _current_z_origin(self: FilamentForce) -> float | None:
    move = self.printer.lookup_object("gcode_move", None)
    if move is None:
        return None
    origin = move.get_status(self.reactor.monotonic()).get("homing_origin")
    if origin is None:
        return None
    z = float(origin.z)
    return z if math.isfinite(z) else None


def _first_layer_z_position(self: FilamentForce) -> tuple[float | None, bool]:
    toolhead = self.printer.lookup_object("toolhead", None)
    if toolhead is None:
        return None, False
    status = toolhead.get_status(self.reactor.monotonic())
    if "z" not in str(status.get("homed_axes", "")):
        return None, False
    gcode_move = self.printer.lookup_object("gcode_move", None)
    if gcode_move is None:
        return None, False
    pos = gcode_move.get_status(self.reactor.monotonic()).get("gcode_position")
    if pos is None:
        return None, False
    return float(pos.z), True


def _qualify_resume_baseline(self: FilamentForce, generation: int) -> float:
    """Collect fresh stationary force after recovery preparation, before RESUME."""
    clock = self._estimated_print_time
    reference = self._diag.reference
    if clock is None or reference is None or not math.isfinite(reference):
        raise RuntimeError("diagnostic baseline unavailable")
    if not self._diagnostic_ready(generation):
        raise RuntimeError("resume context changed")
    self.gcode.run_script_from_command("M400")
    toolhead = self.printer.lookup_object("toolhead")
    now = self.reactor.monotonic()
    queued, estimated, empty = toolhead.check_busy(now)
    if not empty or queued > estimated:
        raise RuntimeError("motion queue not drained")
    position = tuple(toolhead.get_position())
    e_start = self._extruder_pos(now)
    start = clock(now)
    capture = FreeAirDiagnostic(max_sample_gap_s=self.diagnostic_max_sample_gap_s)
    capture.begin(min(self.diagnostic_limit if self.diagnostic_limit > 0 else self.oh_shit_force,
                      self.oh_shit_force))
    capture.reference = reference
    capture.capture(start)
    self._resume_capture = capture
    try:
        end = start + 0.8
        self.reactor.pause(now + 0.8 + 0.25)  # allow buffered sample delivery
        now = self.reactor.monotonic()
        later, estimated, empty = toolhead.check_busy(now)
        if (not self._diagnostic_ready(generation)
                or not empty or later > estimated or later != queued
                or tuple(toolhead.get_position()) != position
                or e_start is None or self._extruder_pos(now) != e_start):
            raise RuntimeError("motion or context changed during baseline qualification")
        if capture.limit_hit or not capture.set_reference(start, end, self.baseline_max_span_g):
            raise RuntimeError("unstable or missing pre-resume force baseline")
        baseline = capture.reference
        if baseline is None or abs(baseline - reference) > self.baseline_max_span_g:
            raise RuntimeError("pre-resume baseline differs from diagnosis")
        # Continuous diagnosis inherits a job tare; validate, never re-tare.
        return reference
    finally:
        self._resume_capture = None


def _resume_after_diagnosis(self: FilamentForce, generation: int) -> None:
    ctl = self.first_layer
    recovery = self._recovery
    first = self._incident_layer == 1
    if (
        not self.auto_resume_enabled or not self._incident_recoverable
        or self._incident_layer is None or not self.enabled or self.suppress
        or not self._diagnostic_ready(generation)
        or not (self.actions.has_template.get(MonitorTemplate.RESUME)
                or self._custom_resume_action)
        or not self._pause_context.owned
        or self._z_ownership.cleanup_pending
    ):
        self.gcode.respond_info("filament_force: auto resume unavailable; remains paused")
        return
    tool = self.actions.pending_tool
    key = tool if tool >= 0 else -1
    bin_i = force_model.speed_bin_index(self._incident_speed, self.speed_bin_edges)
    if (key, bin_i) in self._restored_bins or (key, -1) in self._restored_bins:
        self._fail_recovery("reference still validating")
        return
    book = self._book_for(tool)
    ref = self._force_reference(book, bin_i)
    if ref is None:
        self._fail_recovery("missing learned reference")
        return
    now = self.reactor.monotonic()
    step = 0.0
    if first:
        selected = ctl.recovery_step(
            first_layer_confirmed=self._diag_first_layer, now=now,
            max_total_mm=self.first_layer_z_max_total,
            pulse_means_g=[p.mean_g for p in self._diag.pulses])
        if selected is None:
            self._fail_recovery("first-layer adjustment gate refused")
            return
        step = selected
    elif recovery.ordinary_attempts >= self.auto_resume_max_attempts:
        self._fail_recovery("automatic resume budget exhausted")
        return
    if self._recovery_total >= self.auto_resume_job_max_attempts:
        self._fail_recovery("job automatic recovery budget exhausted")
        return
    # Require a qualified resume template. For Z correction, shift the
    # PAUSE_STATE that Kalico actually restores, rather than the current
    # parked coordinate system (which RESTORE_GCODE_STATE would overwrite).
    move = cast(Any, self.printer.lookup_object("gcode_move", None))
    states = getattr(move, "saved_states", None)
    old_state = states.get("PAUSE_STATE") if isinstance(states, dict) else None
    expected_origin: float | None = None
    updated: dict[str, object] | None = None
    if step:
        try:
            def limits() -> tuple[float, float]:
                th = self.printer.lookup_object("toolhead")
                status = th.get_status(now)
                return status["axis_minimum"].z, status["axis_maximum"].z
            updated, expected_origin = prepare_correction(
                old_state, step, position=self._first_layer_z_position, limits=limits)
        except Exception:
            self._fail_recovery("incompatible or unsafe PAUSE_STATE")
            logging.exception("filament_force cannot shift pause state")
            return
    recovery.state = RecoveryState.RESUMING
    recovery.record_auto_attempt(first=first)
    self._recovery_total += 1
    self._reset_stability()
    recovery.before_z = (ref.score(self._incident_force).z_score
                         if self._diag_trip_source == "band" else None)
    target = self.actions.pending_target
    try:
        self.actions.run_template_if_set(MonitorTemplate.RECOVER, {
            "TOOL": tool, "TARGET": target, "REASON": "jam",
            "MSG": self.last_msg,
        })
        if not self._diagnostic_ready(generation):
            raise RuntimeError("resume preparation changed diagnostic context")
        baseline = self._qualify_resume_baseline(generation)
        if not self._force_ref_locked or self._force_ref != baseline:
            raise RuntimeError("job tare changed during resume preparation")
        if updated is not None:
            stage_correction(self._z_ownership, states, old_state, updated,
                             expected_origin, step, self._current_z_origin)
        book.clear_streaks()
        self._window.reset()
        self._unretract_remaining = 0.0
        self._last_e_pos = self._last_e_time = None
        self._after_idle = True
        # Arm against the qualified reference before underlying resume.
        self._arm()
        self._seen_forward_e = True
        self.actions.clear_pending()
        self._execute_fault_resume(None, "automatic")
        if generation != self._diag_generation:
            return
        acknowledged = self._wait_fault_resume_ack(generation)
        if generation != self._diag_generation:
            return
        if not acknowledged:
            raise RuntimeError("resume not acknowledged")
        self._acknowledge_fault_resume("automatic")
        if expected_origin is not None:
            commit_correction(self._z_ownership, ctl, self._current_z_origin,
                              self.reactor.monotonic)
        # Discard resume-macro motion from statistical windows, not the
        # qualified tare or hard-force dwell.
        self._window.reset()
        self._last_e_pos = self._last_e_time = None
        recovery.start_verification(self.reactor.monotonic(), self.recovery_verify_timeout)
        if step:
            self._publish_event("z_adjusted", step_mm=step, total_mm=ctl.applied_mm)
        self._publish_event("recovery_started", attempts=recovery.attempts,
                            incident_attempts=recovery.incident_attempts,
                            ordinary_attempts=recovery.ordinary_attempts,
                            total_attempts=self._recovery_total)
        self._arm()
        self.reactor.register_callback(lambda _t: self._watch_recovery(generation))
        self.gcode.respond_info("filament_force: resumed; checking frozen force model")
    except Exception:
        logging.exception("filament_force automatic resume failed")
        if generation != self._diag_generation:
            return
        # Resolve a staged correction only from observed coordinates and
        # the actual saved state. Ambiguity requires manual reconciliation.
        reconcile_correction(self._z_ownership, ctl, states, old_state, updated,
                             self._current_z_origin, self.reactor.monotonic)
        self._pause_recovery("resume failed", tool, target)


def _pause_recovery(self: FilamentForce, reason: str, tool: int, target: float) -> None:
    self._fail_recovery(reason)
    self._window.reset()
    self._last_e_pos = self._last_e_time = None
    self._jam_above_since = None
    self._reset_stability()
    self.actions.set_pending(tool=tool, target=target, reason="jam")
    self.gcode.respond_info(f"filament_force: recovery stopped: {reason}")
    if self.actions.in_print_job() and not self._jam_action_paused():
        self._ensure_fault_pause(reason)


def _watch_recovery(self: FilamentForce, generation: int) -> None:
    while generation == self._diag_generation and self._recovery.state is RecoveryState.VERIFYING:
        now = self.reactor.monotonic()
        if now >= self._recovery.deadline:
            self._stop_verification(generation, "verification timeout")
            return
        self.reactor.pause(min(now + 0.5, self._recovery.deadline))


def _stop_verification(self: FilamentForce, generation: int, reason: str) -> None:
    with self.gcode.get_mutex():
        if generation != self._diag_generation or self._recovery.state is not RecoveryState.VERIFYING:
            return
        self._pause_recovery(reason, self.active_tool, self.actions.extruder_target())


def _verify_recovery_window(self: FilamentForce, book: ToolForceBook,
                            bin_i: int, force: float, speed: float,
                            eventtime: float) -> None:
    generation = self._diag_generation
    if eventtime >= self._recovery.deadline:
        self.reactor.register_callback(
            lambda _t: self._stop_verification(generation, "verification timeout"))
        return
    ref = self._force_reference(book, bin_i)
    key = self.active_tool if self.active_tool >= 0 else -1
    if ref is None or (key, bin_i) in self._restored_bins or (key, -1) in self._restored_bins:
        self._recovery.clear_evidence()
        return  # no trusted healthy evidence; independent timeout remains active
    band = ref.score(force)
    if book.runout.learned:
        run = book.runout.mean_stdev()
        low = score_level(
            force, run.mean, run.stdev, high_sigma=self.high_sigma,
            min_delta_g=self.min_delta_g, drop_ratio=self.drop_ratio,
            runout_max_level_g=self.runout_max_level_g,
        )
        if low.kind is AnomalyKind.LOW:
            band = low
    first = self._incident_layer == 1
    needed = self.first_layer_verify_windows if first else self.auto_resume_verify_windows
    recovery = self._recovery
    before = recovery.before_z
    if recovery.observe(band, needed, eventtime=eventtime, max_gap_s=self.confirm_max_gap_s):
        book.clear_streaks()
        self._publish_event("recovery_verified", attempts=recovery.attempts,
                            incident_attempts=recovery.incident_attempts,
                            ordinary_attempts=recovery.ordinary_attempts,
                            total_attempts=self._recovery_total,
                            before_z_score=before, after_z_score=band.z_score,
                            improvement=(1 - band.z_score / before
                                         if before is not None and before > 0 else None))
        self._reset_stability()
        self.gcode.respond_info("filament_force: recovery verified")
        return
    if band.kind is AnomalyKind.NONE or recovery.bad < self.confirm_windows:
        return
    generation = self._diag_generation
    can_retry = (
        band.kind is AnomalyKind.HIGH
        and (not first or (bin_i == force_model.speed_bin_index(self._incident_speed, self.speed_bin_edges)
                           and self._incident_speed > 0
                           and abs(speed - self._incident_speed) <= 0.2 * self._incident_speed
                           and recovery.improved(band.z_score, self.first_layer_min_improvement)))
        and (self.first_layer.adjustments < self.first_layer.max_adjustments if first
             else recovery.ordinary_attempts < self.auto_resume_max_attempts)
        and self._recovery_total < self.auto_resume_job_max_attempts
    )
    if can_retry:
        self.reactor.register_callback(
            lambda _t: self._trip(TripKind.JAM, f"{force:.0f}g", source="band",
                                  force_g=force, expected_generation=generation,
                                   expected_state=RecoveryState.VERIFYING)
        )
    else:
        self.reactor.register_callback(
            lambda _t: self._stop_verification(generation, "force not recovered")
        )


def _force_reference(self: FilamentForce, book: ToolForceBook,
                     bin_i: int) -> ForceReference | None:
    hist = book.bin_hist(bin_i)
    if not hist.learned:
        return None
    stats = hist.mean_stdev()
    ref = ForceReference(stats.mean, stats.stdev, self.high_sigma,
                         self.min_delta_g, self.drop_ratio, self.runout_max_level_g)
    return ref if ref.usable() else None


def _reset_stability(self: FilamentForce) -> None:
    self._stable_since = self._stable_last = None
    self._stable_windows = 0


def _note_stability(self: FilamentForce, now: float, healthy: bool) -> None:
    if not healthy:
        self._reset_stability()
        return
    if self._stable_last is None or not 0 <= now - self._stable_last <= self.confirm_max_gap_s:
        self._stable_since = now
        self._stable_windows = 0
    self._stable_last = now
    self._stable_windows += 1
    if (self._stable_since is not None
        and now - self._stable_since >= self.auto_resume_reset_s
        and self._stable_windows >= self.auto_resume_verify_windows):
        self._recovery.reset_consecutive_attempts()
        self._reset_stability()


def cmd_FILAMENT_FORCE_RESUME(self: FilamentForce, gcmd: GCodeCommand) -> None:
    if self._diag.active or self._recovery.state in (
            RecoveryState.PREPARING, RecoveryState.RESUMING, RecoveryState.VERIFYING):
        raise gcmd.error("filament_force: diagnosis or automatic recovery still running")
    velocity = gcmd.get("VELOCITY", None)
    if self._z_ownership.cleanup_pending:
        raise gcmd.error("filament_force: unresolved Z compensation; cancel and reconcile at idle")
    if not self.actions.pending_recheck:
        gcmd.respond_info("filament_force: no owned fault pause; use ordinary RESUME")
        return
    if self.actions.pending_reason == "protection":
        age = self._sample_health.age(self.reactor.monotonic())
        if age is None or age >= self.sensor_timeout_s:
            raise gcmd.error("filament_force: protection requires fresh sensor samples")
    tool = self.actions.pending_tool
    target = self.actions.pending_target
    reason = self.actions.pending_reason
    if not self.actions.in_print_job():
        self.actions.clear_pending()
        self._recovery.state = RecoveryState.MONITORING
        gcmd.respond_info("filament_force: cleared pending lockout (no active job)")
        return
    if not self._jam_action_paused() or not self._pause_context.owned:
        raise gcmd.error("filament_force: manual recovery requires an owned acknowledged fault pause")
    # A production job must retain the original valid tare; a fault is not
    # evidence of an unloaded nozzle. Legacy test adapters lack tare_mode.
    job_reference = None
    if hasattr(self, "tare_mode"):
        age = self._sample_health.age(self.reactor.monotonic())
        if (not self._force_ref_locked or not math.isfinite(self._force_ref)
                or tool != self.active_tool or age is None or age >= self.sensor_timeout_s):
            raise gcmd.error("filament_force: valid job tare and fresh sensor required; remains paused")
        job_reference = self._force_ref
    self._diag_generation += 1
    generation = self._diag_generation
    self._recovery.state = RecoveryState.RESUMING
    self._recovery.clearance = False
    self._recovery.manual_attempts += 1
    self._reset_stability()
    try:
        self.actions.run_template_if_set(
            MonitorTemplate.RECOVER,
            {"TOOL": tool, "TARGET": target, "REASON": reason, "MSG": self.last_msg},
        )
        if generation != self._diag_generation:
            return
        if (not self._jam_action_paused() or not self.actions.in_print_job()
                or self.actions.pending_tool != tool or self.actions.pending_reason != reason):
            raise RuntimeError("manual recovery context changed")
        book = self._book_for(tool if tool >= 0 else self.active_tool)
        book.clear_streaks()
        tool_key = tool if tool >= 0 else self.active_tool
        for key in self._restored_bins:
            if key[0] == (tool_key if tool_key >= 0 else -1):
                self._restored_bins[key] = 0
        if job_reference is not None:
            age = self._sample_health.age(self.reactor.monotonic())
            if (not self._force_ref_locked or self._force_ref != job_reference
                    or self.active_tool != tool or age is None or age >= self.sensor_timeout_s):
                raise RuntimeError("manual recovery tare or sensor changed")
        self._window.reset()
        self._last_e_pos = self._last_e_time = None
        self._jam_above_since = None
        if job_reference is not None:
            self._arm()
            self._seen_forward_e = True
        self._spike.abort()
        self.actions.clear_pending()
        self._execute_fault_resume(velocity, "manual")
        if generation != self._diag_generation:
            return
        acknowledged = self._wait_fault_resume_ack(generation)
        if generation != self._diag_generation:
            return
        if not acknowledged:
            raise RuntimeError("manual resume not acknowledged")
        self._acknowledge_fault_resume("manual")
        self._recovery.state = RecoveryState.MONITORING
        self._recovery.clear_evidence()
        self._recovery.failure = ""
        self._protection_fault = ""
        gcmd.respond_info("filament_force: manual resume acknowledged; monitor supervised")
    except Exception as exc:
        if generation == self._diag_generation:
            self.actions.set_pending(tool=tool, target=target, reason=reason)
            self._fail_recovery("manual resume failed")
            if self.actions.in_print_job():
                self._ensure_fault_pause("manual resume failed")
        raise gcmd.error(f"filament_force: manual recovery failed: {exc}")

