"""Klippy-side protection execution; independent of statistical scoring.
Host is the legacy Klippy adapter; no direct dependency on another controller.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, cast
from .free_air import FreeAirDiagnostic
from .recovery import RecoveryState
from .band_detection import TripKind
from .signal_core import Sample, WindowLevel
from .online_z import TripObservation, queue_trip
from .strategies import AbsoluteForceConfig, make_absolute
from .runtime_contract import ff_line as _ff_line

if TYPE_CHECKING:
    from .filament_force import FilamentForce


def _unlock_baseline(self: FilamentForce) -> None:
    """Invalidate the tare and the signal state that used it."""
    if getattr(self, "_armed", False):
        self._disarm()
    self._watchdog_started = None
    self._force_ref = 0.0
    self._force_ref_locked = False
    self._last_force_sample_time = None
    self._invalid_windows = 0
    self._window_quality = "unknown"
    self._seen_forward_e = False
    self._jam_above_since = None
    self._live_e_speed = 0.0
    self._live_e_at = None


def queue_protection(self: FilamentForce, eventtime: float, reason: str) -> bool:
    """One queued stop per generation; keep escalation ownership with its callback."""
    if self._protection_queued:
        return False
    # Capture why we stopped before trying to acquire a busy G-code mutex.
    self._protection_fault = reason
    logging.warning("filament_force: protection requested: %s (generation=%s)",
                    reason, self._diag_generation)
    self._protection_queued = True
    self._protection_queued_at = eventtime
    self._protection_escalated = False
    generation = self._diag_generation
    self._protection_generation = generation
    self.reactor.register_callback(lambda _t: self._stop_unprotected(generation, reason))
    return True


def clear_protection_queue(self: FilamentForce) -> None:
    self._protection_queued = False
    self._protection_queued_at = None
    self._protection_generation = None
    self._protection_escalated = False


def _protection_watchdog(self: FilamentForce, eventtime: float) -> float:
    # Independent of E-window completion and the sample callback.
    next_time = eventtime + 0.25
    if hasattr(self, "_tare_job"):
        self._sync_tare_job()
    if not self.enabled or not self.actions.is_printing():
        self._watchdog_started = None
        return next_time
    # Live printing must not be exempt merely because a recovery macro
    # is still running. Explicit toolchange suppression is retained only
    # outside a fault/recovery transaction.
    if self.suppress and self._recovery.state is RecoveryState.MONITORING:
        self._watchdog_started = None
        return next_time
    if self._jam_action_paused():
        self._watchdog_started = None
        return next_time
    if self._watchdog_started is None:
        self._watchdog_started = eventtime
    reason = ""
    if self._z_ownership.cleanup_pending:
        reason = "unresolved previous Z compensation"
    elif self.actions.pending_recheck:
        reason = "unacknowledged fault pause or bypassed resume"
    elif not self._force_ref_locked:
        # The probe owns the stream until hot tare. Keep Z and fault guards live.
        self._watchdog_started = None
    elif self._sample_health.stale(eventtime, self._watchdog_started, self.sensor_timeout_s):
        reason = "load cell stream stale"
    if reason and queue_protection(self, eventtime, reason):
        pass
    elif (self._protection_queued and self._protection_queued_at is not None
          and eventtime - self._protection_queued_at >= getattr(
              self, "protection_pause_timeout_s", self.sensor_timeout_s)
          and not self._protection_escalated):
        # PAUSE may be waiting for the G-code mutex held by RESUME.
        # Escalate without acquiring that mutex if printing continues.
        self._protection_escalated = True
        cast(Any, self.printer).invoke_shutdown(
            f"filament_force: protection pause deadline exceeded ({self._protection_fault})")
    return next_time


def _stop_unprotected(self: FilamentForce, generation: int, reason: str) -> None:
    try:
        with self.gcode.get_mutex():
            if (generation != self._diag_generation or not self.actions.is_printing()
                    or self._jam_action_paused() or not self.enabled
                    or (self.suppress and self._recovery.state is RecoveryState.MONITORING)):
                return
            self._protection_fault = reason
            self._diag_generation += 1
            self._incident_recoverable = False
            # A sensor fault outside recovery starts its own incident.
            if reason in ("load cell stream stale", "force baseline unavailable", "force window quality invalid"):
                if self._recovery.state is RecoveryState.MONITORING:
                    self._incident_state.begin()
                    self._incident_id = None
                    self._incident_filename = ""
                if getattr(self, "event_enabled", False):
                    try:
                        stats = self.printer.lookup_object("print_stats", None)
                        filename = stats.get_status(self.reactor.monotonic()).get("filename", "") if stats is not None else ""
                        self._incident_filename = str(filename or "")
                        event = self._publish_event(
                            "sensor_fault", reason=reason, source="watchdog",
                            tool=self.active_tool, filename=self._incident_filename,
                            sensor=self.sensor_name,
                            sensor_last_sample_age_s=self._sample_health.age(self.reactor.monotonic()),
                            baseline_locked=self._force_ref_locked,
                            window=self._event_journal.trace(
                                self._force_ref if self._force_ref_locked else None))
                        if event is not None and self._incident_id is None:
                            self._incident_id = str(event["event_id"])
                    except Exception:
                        logging.exception("filament_force sensor fault telemetry failed")
            self._fail_recovery(reason)
            self._window.reset()
            self.actions.set_pending(tool=self.active_tool,
                                     target=self.actions.extruder_target(), reason="protection")
            self.gcode.respond_info("filament_force protection: " + reason)
            self._ensure_fault_pause(reason)
    finally:
        # A reset can release this ticket while its callback waits on the
        # G-code mutex. Never clear a later job's pending protection.
        owner = getattr(self, "_protection_generation", None)
        if owner is None or owner == generation:
            clear_protection_queue(self)


def _queue_diagnostic_shutdown(self: FilamentForce, diagnostic: FreeAirDiagnostic) -> None:
    # A host shutdown request is stronger than PAUSE, but is not a
    # guaranteed instantaneous MCU/drive interlock.
    if not self.diagnostic_shutdown_on_limit:
        return
    generation = self._diag_generation
    if (self._diagnostic_stop_queued
            and getattr(self, "_diagnostic_stop_generation", None) == generation):
        return
    self._diagnostic_stop_queued = True
    self._diagnostic_stop_generation = generation
    def stop(_eventtime: float) -> None:
        try:
            if generation == self._diag_generation and diagnostic.limit_hit:
                cast(Any, self.printer).invoke_shutdown(
                    "filament_force: diagnostic force limit exceeded")
        finally:
            if self._diagnostic_stop_generation == generation:
                self._diagnostic_stop_queued = False
                self._diagnostic_stop_generation = None
    self.reactor.register_callback(stop)


def observe_hard_force(self: FilamentForce, sample: Sample) -> None:
    oh_shit_ok = (
        self._force_ref_locked
        and self._seen_forward_e
        and not self.actions.pending_recheck
    )
    layers = getattr(self, "_layers", None)
    if layers is not None and layers.ignore_sample(sample.timestamp, self.active_tool):
        self._jam_above_since = None
        return
    raw = abs(sample.force - self._force_ref)
    config = AbsoluteForceConfig(self.oh_shit_force, self.jam_dwell_s,
                                 self.window_max_sample_gap_s)
    strategy = getattr(self, "_primary_absolute", None)
    if strategy is None:
        strategy = self._primary_absolute = make_absolute(config)
    # Preserve the existing host lifecycle reset and runtime SET semantics.
    strategy.config = config
    strategy.above_since = self._jam_above_since
    due = strategy.observe_sample(sample, reference=self._force_ref,
                                  eligible=oh_shit_ok)
    next_since = strategy.above_since
    if due and not self._spike.active:
        logging.info(
            _ff_line(
                "trip",
                {
                    "kind": TripKind.JAM.value,
                    "tool": self.active_tool,
                    "bin": self._last_bin,
                    "raw_g": f"{raw:.1f}",
                    "mean_g": "-",
                    "z": "-",
                    "reason": "oh_shit_force",
                },
            )
        )
        layers = getattr(self, "_layers", None)
        speed = (self._live_e_speed if self._live_e_at is not None
                 and self.reactor.monotonic() - self._live_e_at <= 2 * self.poll_interval else 0.0)
        observation = (TripObservation(sample.timestamp, layers.at(sample.timestamp), speed)
                       if layers is not None else None)
        queue_trip(self, TripKind.JAM, f"{raw:.0f}g", source="hard", force_g=raw,
                   observation=observation)
    self._jam_above_since = next_since


def qualify_window(self: FilamentForce, completed: WindowLevel, eventtime: float) -> bool:
    quality = completed.qualified(min_samples=self.window_min_samples,
                                 max_gap_s=self.window_max_sample_gap_s,
                                 edge_allowance_s=self.poll_interval + self.sample_max_age_s)
    self._window_quality = "valid" if quality else "invalid"
    if not quality:
        self._invalid_windows += 1
        self._book_for(self.active_tool).clear_streaks()
        self._recovery.clear_evidence()
        self._reset_stability()
        key = self.active_tool if self.active_tool >= 0 else -1
        for pending in self._restored_bins:
            if pending[0] == key:
                self._restored_bins[pending] = 0
        if self._invalid_windows >= self.confirm_windows:
            queue_protection(self, eventtime, "force window quality invalid")
        return False
    self._invalid_windows = 0
    return True
