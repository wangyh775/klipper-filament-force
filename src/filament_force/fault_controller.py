"""Fault lifecycle and weak pause/resume actions; host coordinates runtime state.
Host is the legacy Klippy adapter; no direct dependency on another controller.
"""
from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, cast
from .band_detection import TripKind
from .free_air import FreeAirDiagnostic
from .pause import MonitorTemplate
from .pause_context import PauseContext
from .recovery import Recovery, RecoveryState
from .protection_controller import clear_protection_queue
from .online_z import QueuedTrip, TripObservation, try_online_z
from .runtime_contract import JAM_ACTION as _JAM_ACTION, CONFIRMED_JAM_ACTION as _CONFIRMED_JAM_ACTION, PAUSE_ACTION as _PAUSE_ACTION, RESUME_ACTION as _RESUME_ACTION

if TYPE_CHECKING:
    from .filament_force import FilamentForce
    from klippy.configfile import ConfigWrapper
    from klippy.gcode import GCodeCommand


def _handle_job_reset(self: FilamentForce, *args: object) -> None:
    """Checkpoint the model and release state owned by the old job."""
    del args
    self._save_model_store(checkpoint=True)
    self._diag_generation += 1
    if hasattr(self, "_layers"):
        self._layers.clear()
        self._queued_trip = None
        self._online_z = self._online_z_after = self._online_z_healthy = None
    self._incident_state.end()
    self._watchdog_started = None
    clear_protection_queue(self)
    self._protection_fault = ""
    self._recovery = Recovery()
    self._incident_id = None
    self._incident_filename = ""
    self._pause_context = PauseContext()
    self._recovery_total = 0
    self._reset_stability()
    if hasattr(self, "_event_journal"):
        self._event_journal.clear_trace()
    self._incident_recoverable = False
    self.actions.clear_pending()
    for book in self.books.values():
        book.clear_streaks()
    for key in self._restored_bins:
        self._restored_bins[key] = 0
    self._jam_above_since = None
    if hasattr(self, "_tare_job"):
        self._tare_job = None
        self._unlock_baseline()
        self._window.reset()
        self._last_e_pos = self._last_e_time = None
    if self._diag.active:
        self._diag.abort()
    self._diag_attempted = False
    self._diag_trip_source = ""
    self._diag_first_layer = False
    self.first_layer.reset()
    if self._z_ownership.finish_job():
        # The staged/applied record is already durable. Checkpoint the
        # pending cleanup state; failure leaves a manual-only lockout.
        try:
            self._z_ownership.checkpoint()
        except Exception:
            logging.exception("filament_force cannot checkpoint Z cleanup")
        generation = self._diag_generation
        self.reactor.register_callback(lambda _t: self._undo_recovery_z(generation))


def _register_jam_action(self: FilamentForce, config: ConfigWrapper) -> None:
    self._custom_jam_action = any(
        section.get_name().split()[-1].upper() == _JAM_ACTION
        for section in config.get_prefix_sections("gcode_macro ")
    )
    if not self._custom_jam_action:
        self.gcode.register_command(_JAM_ACTION, self._default_jam_action)
    configured = {section.get_name().split()[-1].upper()
                  for section in config.get_prefix_sections("gcode_macro ")}
    if _CONFIRMED_JAM_ACTION not in configured:
        self.gcode.register_command(_CONFIRMED_JAM_ACTION, self._default_confirmed_jam_action)
    if _PAUSE_ACTION not in configured:
        self.gcode.register_command(_PAUSE_ACTION, self._default_fault_pause_action)
    self._custom_resume_action = _RESUME_ACTION in configured
    if not self._custom_resume_action:
        self.gcode.register_command(_RESUME_ACTION, self._default_fault_resume_action)


def install_resume_router(self: FilamentForce) -> None:
    """Capture the final RESUME handler after gcode_macro rename_existing."""
    # Klippy stubs omit the unregister overload used by rename_existing.
    original = cast(Any, self.gcode).register_command("RESUME", None)
    if original is None:
        return

    def resume(gcmd: GCodeCommand) -> None:
        # Both recovery paths clear pending only after checks, before the
        # action calls RESUME again. Never fall through on a rejected check.
        if self.actions.pending_recheck:
            self.cmd_FILAMENT_FORCE_RESUME(gcmd)
        else:
            original(gcmd)

    self.gcode.register_command("RESUME", resume)


def _default_fault_pause_action(self: FilamentForce, _gcmd: GCodeCommand) -> None:
    self.gcode.run_script_from_command("PAUSE")


def _default_fault_resume_action(self: FilamentForce, gcmd: GCodeCommand) -> None:
    self.actions.do_resume(gcmd.get("VELOCITY", None))


def _execute_fault_resume(self: FilamentForce, velocity: str | None, mode: str) -> None:
    if not self._pause_context.owned:
        raise RuntimeError("fault pause ownership not acknowledged")
    suffix = "" if velocity is None else f" VELOCITY={velocity}"
    self.gcode.run_script_from_command(
        f"{_RESUME_ACTION} MODE={mode} REASON={self._pause_context.reason}" + suffix)


def _wait_fault_resume_ack(self: FilamentForce, generation: int) -> bool:
    # virtual_sdcard.do_resume schedules work_handler; print_stats changes
    # in that handler, not necessarily before the native command returns.
    deadline = self.reactor.monotonic() + 2.0
    while generation == self._diag_generation:
        if not self._jam_action_paused() and self.actions.is_printing():
            return True
        now = self.reactor.monotonic()
        if not self.actions.in_print_job() or now >= deadline:
            return False
        self.reactor.pause(min(now + 0.05, deadline))
    return False


def _acknowledge_fault_resume(self: FilamentForce, mode: str) -> None:
    self._pause_context.resume(mode)
    self._publish_event("resume", print_state=self.actions.print_stats_state(),
                        **self._pause_context.status())


def _default_confirmed_jam_action(self: FilamentForce, _gcmd: GCodeCommand) -> None:
    self.gcode.respond_info("filament_force: free-air high resistance; inspect while paused")


def _default_jam_action(self: FilamentForce, _gcmd: GCodeCommand) -> None:
    """Default post-pause preparation is a no-op; never pause independently."""
    if not self._jam_action_paused():
        self.gcode.respond_info("filament_force: JAM_ACTION requires a fault pause")


def _jam_action_paused(self: FilamentForce) -> bool:
    pause = self.printer.lookup_object("pause_resume", None)
    if pause is not None:
        return bool(pause.get_status(self.reactor.monotonic()).get("is_paused"))
    return self.actions.print_stats_state() == "paused"


def _ensure_fault_pause(self: FilamentForce, reason: str) -> bool:
    """Run the weak fault action, then acknowledge actual pause separately."""
    try:
        if self._jam_action_paused():
            # Do not claim an already-paused job that we did not pause.
            return True
        if not self.actions.is_printing():
            return False
        category = self.actions.pending_reason or "protection"
        self._pause_context.request(category, getattr(self, "_incident_id", None))
        self.gcode.run_script_from_command(
            f"{_PAUSE_ACTION} REASON={category}\nM400")
        if self._jam_action_paused():
            self._pause_context.acknowledge()
            self._publish_event("pause", print_state=self.actions.print_stats_state(),
                                **self._pause_context.status())
            return True
    except Exception:
        logging.exception("filament_force fault pause failed")
    if self.actions.in_print_job():
        cast(Any, self.printer).invoke_shutdown(
            "filament_force: fault pause not acknowledged: " + reason)
    return False


def cmd_FILAMENT_FORCE_PAUSE(self: FilamentForce, gcmd: GCodeCommand) -> None:
    """Explicit module-owned pause; never fabricates a detected jam."""
    if not self.actions.is_printing() or self._jam_action_paused():
        raise gcmd.error("filament_force: fault pause requires active unpaused print")
    if self.actions.pending_recheck or self._recovery.state is not RecoveryState.MONITORING:
        raise gcmd.error("filament_force: fault/recovery already pending")
    self._diag_generation += 1
    self._incident_state.begin()
    self._incident_id = None
    stats = self.printer.lookup_object("print_stats", None)
    self._incident_filename = str(stats.get_status(self.reactor.monotonic()).get("filename") or "") if stats is not None else ""
    self._incident_recoverable = False
    self.actions.set_pending(tool=self.active_tool, target=self.actions.extruder_target(),
                             reason="manual")
    self._recovery.state = RecoveryState.WAITING_RECOVERY
    self._recovery.clearance = False
    if not self._ensure_fault_pause("explicit fault pause"):
        self._fail_recovery("explicit fault pause not acknowledged")
        raise gcmd.error("filament_force: fault pause not acknowledged")


def _run_jam_action(self: FilamentForce, tool: int, target: float, force_g: float) -> None:
    self.actions.set_pending(tool=tool, target=target, reason=TripKind.JAM.value)
    self._recovery.prepare()
    generation = self._diag_generation
    self.gcode.respond_info(f"{self.last_msg}. Preparing diagnosis.")
    try:
        if not self._ensure_fault_pause("jam"):
            self._fail_recovery("pause not acknowledged")
            return
        if generation != self._diag_generation:
            return
        self.actions.run_template_if_set(MonitorTemplate.JAM, {
            "TOOL": tool, "REASON": "jam", "MSG": self.last_msg, "TARGET": target,
        })
        self.gcode.run_script_from_command(
            f"{_JAM_ACTION} TOOL={tool} FORCE_G={force_g:.3f}"
            f" TARGET={target:.2f} FIRST_LAYER={int(self._diag_first_layer)}"
            f" SOURCE={self._diag_trip_source} E_SPEED={self._incident_speed:.3f}"
        )
        self.gcode.run_script_from_command("M400")
        if generation != self._diag_generation:
            return
        if not self._jam_action_paused():
            self._ensure_fault_pause("preparation did not remain paused")
            self._fail_recovery("preparation did not remain paused")
            return
        self._recovery.state = RecoveryState.WAITING_DIAGNOSIS
        hint = ""
        if self._incident_layer in (1, 2, 3):
            hint = (" If extrusion is normal and supervised, "
                    f"FILAMENT_FORCE_IGNORE_JAM UNTIL_LAYER={self._incident_layer} then RESUME. "
                    "Disables ALL jam trips through that layer.")
        self.gcode.respond_info(
            "filament_force: Jam pause confirmed. Check FILAMENT_FORCE_QUERY. "
            "Wait for any automatic recovery to finish. If still paused, clear the fault and "
            "use RESUME (or FILAMENT_FORCE_RESUME)." + hint)
        if self.diagnostic_enabled and self.diagnostic_auto and self._recovery.clearance:
            self.reactor.register_callback(lambda _t: self._auto_diagnose(generation))
    except Exception:
        self._fail_recovery("preparation strategy failed")
        logging.exception("filament_force pre-diagnosis strategy failed")
        if self.actions.in_print_job() and not self._jam_action_paused():
            self._ensure_fault_pause("preparation strategy failed")


def _trip(
    self: FilamentForce, kind: TripKind, detail: str,
    *, source: str = "hard", force_g: float = 0.0,
    expected_generation: int | None = None,
    expected_state: RecoveryState | None = None,
    observation: TripObservation | None = None,
) -> None:
    if expected_state is not None and self._recovery.state is not expected_state:
        return
    if expected_generation is not None and expected_generation != self._diag_generation:
        return
    if self._triggering or self.actions.pending_recheck:
        return
    generation = self._diag_generation
    self._triggering = True
    try:
        with self.gcode.get_mutex():
            if (generation != self._diag_generation or self.actions.pending_recheck
                    or (expected_state is not None and self._recovery.state is not expected_state)):
                return
            if observation is None:
                self._handle_trip(kind, detail, source, force_g)
            elif not try_online_z(self, QueuedTrip(kind, detail, source, force_g,
                                                  observation, generation)):
                self._handle_trip(kind, detail, source, force_g, observation=observation)
    finally:
        self._triggering = False


def _handle_trip(
    self: FilamentForce, kind: TripKind, detail: str, source: str, force_g: float,
    *, observation: TripObservation | None = None,
) -> None:
    printing = self.actions.is_printing()
    if not printing and not self._test_runout:
        return
    was_verifying = self._recovery.state is RecoveryState.VERIFYING
    if not was_verifying:
        self._recovery.begin_incident()
    self._diag_generation += 1
    if not was_verifying or self._incident_state.local_generation is None:
        self._incident_state.begin()
    self._reset_stability()
    self._incident_force = force_g
    self._incident_speed = self._last_e_speed if source != "hard" else (
        self._live_e_speed if self._live_e_at is not None
        and self.reactor.monotonic() - self._live_e_at <= 2 * self.poll_interval else 0.0
    )
    self._incident_layer = None
    if observation is not None:
        self._incident_speed = observation.speed
    self._incident_recoverable = source in ("band", "hard") and not (was_verifying and source == "hard")
    self._spike.abort()
    tool = self.active_tool
    target = self.actions.extruder_target()
    self.last_trip = kind
    self._diag_attempted = False
    self._diag = FreeAirDiagnostic(max_sample_gap_s=self.diagnostic_max_sample_gap_s)
    # Freeze the incident reference before the pause/park macros move anything.
    if getattr(self, "_force_ref_locked", False):
        self._diag.reference = self._force_ref
    self._diag_trip_source = source
    self._diag_first_layer = False
    if kind is TripKind.JAM:
        try:
            layer = observation.layer if observation is not None else None
            if observation is None:
                stats_obj = self.printer.lookup_object("print_stats", None)
                if stats_obj is not None:
                    layer = (stats_obj.get_status(self.reactor.monotonic()).get("info") or {}).get("current_layer")
            self._incident_layer = layer if type(layer) is int and layer > 0 else None
            z, homed = self._first_layer_z_position()
            self._diag_first_layer = (
                self._incident_layer == 1 and homed and z is not None and math.isfinite(z)
                and z >= 0.0
            )
        except Exception:
            logging.exception("filament_force: could not capture trip layer")
    self.last_msg = f"filament_force {kind.value} ({detail}; source={source})"
    if printing and getattr(self, "event_enabled", False):
        try:
            stats_obj = self.printer.lookup_object("print_stats", None)
            filename = stats_obj.get_status(self.reactor.monotonic()).get("filename", "") if stats_obj is not None else ""
            self._incident_id = None
            self._incident_filename = str(filename or "")
            event = self._publish_event(
                "jam_detected" if kind is TripKind.JAM else "runout_detected",
                source=source, force_g=force_g, layer=self._incident_layer,
                tool=tool, e_speed_mm_s=self._incident_speed, target_c=target,
                filename=filename, window=self._event_journal.trace(
                    self._force_ref if self._force_ref_locked else None),
                detection_length_mm=self.detection_length,
                absolute_limit_g=self.oh_shit_force,
            )
            if event is not None:
                self._incident_id = str(event["event_id"])
        except Exception:
            logging.exception("filament_force trip telemetry failed")
    if kind is TripKind.RUNOUT:
        self._fail_recovery("runout")
        try:
            self.actions.run_template_if_set(MonitorTemplate.RUNOUT, {
                "TOOL": tool, "REASON": kind.value,
                "MSG": self.last_msg, "TARGET": target,
            })
        except Exception:
            logging.exception("filament_force: runout hook failed")
    if not printing:
        self._log_info(f"{self.last_msg}. Idle test - no pause.")
    elif self.actions.in_print_job():
        if kind is TripKind.JAM:
            self._run_jam_action(tool, target, force_g)
        else:
            self.actions.set_pending(tool=tool, target=target, reason=kind.value)
            self.gcode.respond_info(f"{self.last_msg}. Pausing - fix filament, then RESUME.")
            self._ensure_fault_pause("runout")


def _fail_recovery(self: FilamentForce, reason: str) -> None:
    previous = self._recovery.state
    changed = previous is not RecoveryState.FAILED or self._recovery.failure != reason
    self._recovery.fail(reason)
    if changed:
        self._publish_event("recovery_failed", reason=reason,
                            previous_state=previous.value)


def _handle_model_shutdown(self: FilamentForce) -> None:
    self._diag_generation += 1
    self._diag.abort()
    self._fail_recovery("shutdown")
    self._save_model_store(checkpoint=True)

