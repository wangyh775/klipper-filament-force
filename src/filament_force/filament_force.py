"""
# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.
"""

# E-gated per-tool filament health via the toolhead load cell.
#
# Config section: [filament_force]
#
# Continuous detection: sustained forward-E force drop (global runout) and
# high-force jam against that tool's per e-speed-bin learned force
# (sigma_jam, default on). oh_shit_force is a separate absolute trip.
# Soft-pauses via pause.MonitorActions.
#
# Presence probe (retract -> deretract spike) is on-demand only via
# FILAMENT_FORCE_CHECK_SPIKE - not part of continuous detection.
#
# FILAMENT_FORCE_CAL_OH_SHIT cold-extrudes to measure a jam peak and set
# oh_shit_force to a fraction of that peak.
#
# Default continuous_detection: True.

from __future__ import annotations

import logging
import math
from concurrent.futures import Future, ThreadPoolExecutor
from typing import TYPE_CHECKING, Any, cast

from . import signal_core as force_signal, force_model, detection_policy
from .signal_core import is_short_bead, oh_shit_from_jam_peak
from .calibration import SpikeCheck as SpikeCheck, OhShitCal as OhShitCal, allow_cold_extrude as allow_cold_extrude
from .recording import Recorder
from .context import LayerTimeline, OperatingContext
from .online_z import PendingCorrection, QueuedTrip, TripObservation, queue_trip
from .z_strategy import Z_STRATEGIES
from . import protection_controller, fault_controller, diagnostic_controller, recovery_controller, model_lifecycle, event_adapter
from .runtime_contract import ff_line as _ff_line
from .incident import IncidentContext
from .detection_policy import BandResult, TripKind
from .pause import MonitorActions, MonitorTemplate
from .first_layer import FirstLayerZControl
from .model_store import ModelStore
from .free_air import Diagnosis, FreeAirDiagnostic
from .recovery import Recovery, RecoveryState
from .z_ownership import ZOwnership
from .pause_context import PauseContext
from .events import EventJournal, event_manifest
from .protection import SampleHealth
from .tare import TareCapture
from . import tare_controller
from .section_config import SectionConfig, primary_statistical
from .continuous_diagnostic import ContinuousEvidence
from .strategies import (AbsoluteForceConfig, ConfiguredWindowStrategy, RUNTIME_STRATEGIES,
                         make_absolute, make_speed_bin_source, make_statistical)

if TYPE_CHECKING:
    from klippy.configfile import ConfigWrapper
    from klippy.extras.load_cell import LoadCell
    from klippy.gcode import GCodeCommand, GCodeDispatch
    from klippy.klippy import Printer
    from klippy.reactor import SelectReactor


def _resolve_load_cell(sensor: object) -> LoadCell:
    """Return the LoadCell that streams force via add_client.

    Accepts a [load_cell] object directly, or a [load_cell_probe] wrapper
    that owns ``_load_cell`` (Kalico LoadCellPrinterProbe).
    """
    # Kalico's [load_cell_probe].add_client streams *tap events*, not
    # continuous force samples. Resolve its inner calibrated load cell first.
    inner = getattr(sensor, "_load_cell", None)
    if inner is None:
        getter = getattr(sensor, "get_load_cell", None)
        if getter is not None:
            inner = getter()
    if inner is not None and hasattr(inner, "add_client"):
        return cast(Any, inner)
    if hasattr(sensor, "add_client"):
        return cast(Any, sensor)
    raise ValueError(
        "sensor does not provide load-cell force streaming"
        " (expected [load_cell] or [load_cell_probe])"
    )


class FilamentForce:
    model_learning: bool = True
    runout_detection: bool = True
    # Set by fault_controller during weak-hook registration.
    _custom_jam_action: bool
    _custom_resume_action: bool

    # Bind extracted implementations directly. Python method descriptors keep
    # callback signatures and instance-level overrides; no forwarding bodies.
    # model_lifecycle
    _model_fingerprint = model_lifecycle._model_fingerprint
    _load_model_store = model_lifecycle._load_model_store
    _model_save_status = model_lifecycle._model_save_status
    _model_summary = model_lifecycle._model_summary
    _record_model_save_error = model_lifecycle._record_model_save_error
    _collect_model_save = model_lifecycle._collect_model_save
    _queue_model_save = model_lifecycle._queue_model_save
    _save_model_store = model_lifecycle._save_model_store
    _model_save_event = model_lifecycle._model_save_event
    _model_result_event = model_lifecycle._model_result_event
    _rebuild_books = model_lifecycle._rebuild_books
    _handle_model_shutdown = fault_controller._handle_model_shutdown
    _handle_model_disconnect = model_lifecycle._handle_model_disconnect
    _persist_reset = model_lifecycle._persist_reset
    # fault_controller
    _handle_job_reset = fault_controller._handle_job_reset
    _register_jam_action = fault_controller._register_jam_action
    _default_fault_pause_action = fault_controller._default_fault_pause_action
    _default_fault_resume_action = fault_controller._default_fault_resume_action
    _execute_fault_resume = fault_controller._execute_fault_resume
    _wait_fault_resume_ack = fault_controller._wait_fault_resume_ack
    _acknowledge_fault_resume = fault_controller._acknowledge_fault_resume
    _default_confirmed_jam_action = fault_controller._default_confirmed_jam_action
    _default_jam_action = fault_controller._default_jam_action
    _jam_action_paused = fault_controller._jam_action_paused
    _ensure_fault_pause = fault_controller._ensure_fault_pause
    cmd_FILAMENT_FORCE_PAUSE = fault_controller.cmd_FILAMENT_FORCE_PAUSE
    _run_jam_action = fault_controller._run_jam_action
    _trip = fault_controller._trip
    _handle_trip = fault_controller._handle_trip
    _fail_recovery = fault_controller._fail_recovery
    # recovery_controller
    _undo_recovery_z = recovery_controller._undo_recovery_z
    cmd_FILAMENT_FORCE_Z_ACK = recovery_controller.cmd_FILAMENT_FORCE_Z_ACK
    _current_z_origin = recovery_controller._current_z_origin
    _first_layer_z_position = recovery_controller._first_layer_z_position
    _qualify_resume_baseline = recovery_controller._qualify_resume_baseline
    _resume_after_diagnosis = recovery_controller._resume_after_diagnosis
    _pause_recovery = recovery_controller._pause_recovery
    _watch_recovery = recovery_controller._watch_recovery
    _stop_verification = recovery_controller._stop_verification
    _verify_recovery_window = recovery_controller._verify_recovery_window
    _force_reference = recovery_controller._force_reference
    _reset_stability = recovery_controller._reset_stability
    _note_stability = recovery_controller._note_stability
    cmd_FILAMENT_FORCE_RESUME = recovery_controller.cmd_FILAMENT_FORCE_RESUME
    cmd_FILAMENT_FORCE_PREFLIGHT = tare_controller.cmd_FILAMENT_FORCE_PREFLIGHT
    cmd_FILAMENT_FORCE_TARE = tare_controller.cmd_FILAMENT_FORCE_TARE
    _sync_tare_job = tare_controller._sync_tare_job
    # protection_controller
    _unlock_baseline = protection_controller._unlock_baseline
    _protection_watchdog = protection_controller._protection_watchdog
    _stop_unprotected = protection_controller._stop_unprotected
    _queue_diagnostic_shutdown = protection_controller._queue_diagnostic_shutdown
    # diagnostic_controller
    _diagnostic_ready = diagnostic_controller._diagnostic_ready
    cmd_FILAMENT_FORCE_DIAGNOSE = diagnostic_controller.cmd_FILAMENT_FORCE_DIAGNOSE
    cmd_FILAMENT_FORCE_DIAG_READY = diagnostic_controller.cmd_FILAMENT_FORCE_DIAG_READY
    _auto_diagnose = diagnostic_controller._auto_diagnose
    # event_adapter
    _publish_event = event_adapter._publish_event
    _notify_event = event_adapter._notify_event

    @property
    def _incident_state(self) -> IncidentContext:
        # Also supports legacy test/extension construction without __init__.
        if not hasattr(self, "_incident"):
            self._incident = IncidentContext()
        return self._incident

    @property
    def _diag_generation(self) -> int:
        return self._incident_state.generation

    @_diag_generation.setter
    def _diag_generation(self, value: int) -> None:
        self._incident_state.generation = value

    @property
    def _incident_id(self) -> str | None:
        return self._incident_state.event_id

    @_incident_id.setter
    def _incident_id(self, value: str | None) -> None:
        self._incident_state.event_id = value

    @property
    def _incident_filename(self) -> str:
        return self._incident_state.filename

    @_incident_filename.setter
    def _incident_filename(self, value: str) -> None:
        self._incident_state.filename = value

    @property
    def _incident_speed(self) -> float:
        return self._incident_state.speed

    @_incident_speed.setter
    def _incident_speed(self, value: float) -> None:
        self._incident_state.speed = value

    @property
    def _incident_force(self) -> float:
        return self._incident_state.force

    @_incident_force.setter
    def _incident_force(self, value: float) -> None:
        self._incident_state.force = value

    @property
    def _incident_layer(self) -> int | None:
        return self._incident_state.layer

    @_incident_layer.setter
    def _incident_layer(self, value: int | None) -> None:
        self._incident_state.layer = value

    @property
    def _incident_recoverable(self) -> bool:
        return self._incident_state.recoverable

    @_incident_recoverable.setter
    def _incident_recoverable(self, value: bool) -> None:
        self._incident_state.recoverable = value

    def __init__(self, config: ConfigWrapper) -> None:
        sections = SectionConfig(config)
        z_adjust = sections.z_adjust
        diagnostic = sections.diagnostic
        self.printer: Printer = config.get_printer()
        self.reactor: SelectReactor = self.printer.get_reactor()
        self.gcode: GCodeDispatch = self.printer.lookup_object("gcode")
        self.actions = MonitorActions(
            sections.gcode,
            template_keys={
                MonitorTemplate.RUNOUT: "runout_gcode",
                MonitorTemplate.JAM: "jam_gcode",
                MonitorTemplate.RECOVER: "recover_gcode",
                MonitorTemplate.RESUME: "resume_gcode",
            },
        )

        self._pause_context = PauseContext()

        self.z_adjust_first_layers = z_adjust.getint("z_adjust_first_layers", 1, minval=1)
        self.learn_from_layer = config.getint("learn_from_layer", 2, minval=1)
        self.statistical_strategy = config.getchoice(
            "statistical_strategy", {name: name for name in RUNTIME_STRATEGIES.windows},
            "statistical_force")
        self.z_adjust_statistical_strategy = z_adjust.getchoice(
            "z_adjust_statistical_strategy", {name: name for name in Z_STRATEGIES}, "force_error")
        self.z_adjust_force_slope_g_per_mm = z_adjust.getfloat(
            "z_adjust_force_slope_g_per_mm", None, above=0.0)
        slope = self.z_adjust_force_slope_g_per_mm
        if ((slope is not None and not math.isfinite(slope))
                or (sections.z_enabled and self.z_adjust_statistical_strategy == "force_error"
                    and slope is None)):
            raise config.error("filament_force: configure a finite measured "
                               "z_adjust_force_slope_g_per_mm for force_error")
        self._layers = LayerTimeline()
        self._queued_trip: QueuedTrip | None = None
        self._online_z: PendingCorrection | None = None
        self._online_z_after: float | None = None
        self._online_z_healthy: int | None = None
        max_height = z_adjust.getfloat("first_layer_z_max_height", None, above=0.0)
        if max_height is not None and not math.isfinite(max_height):
            raise config.error("filament_force: first_layer_z_max_height must be finite")
        self.first_layer = FirstLayerZControl(
            enabled=sections.z_enabled,
            step_mm=z_adjust.getfloat("first_layer_z_step", 0.05, above=0.0, maxval=0.05),
            max_adjustments=z_adjust.getint("first_layer_z_max_adjustments", 3, minval=1, maxval=10),
            cooldown_s=z_adjust.getfloat("first_layer_z_cooldown_s", 10.0, minval=0.0),
            max_height_mm=max_height,
        )
        self.diagnostic_enabled = sections.diagnostic_enabled
        self.diagnostic_auto = diagnostic.getboolean("auto", False)
        self.diagnostic_match_speed = diagnostic.getboolean("match_speed", False)
        self.auto_resume_enabled = diagnostic.getboolean("auto_resume_enabled", False)
        self.manual_recovery_layers = diagnostic.getint("manual_recovery_layers", 1, minval=1)
        if (self.first_layer.enabled and self.auto_resume_enabled
                and self.manual_recovery_layers < self.z_adjust_first_layers):
            raise config.error("filament_force: manual_recovery_layers must cover "
                               "z_adjust_first_layers when both features are enabled")
        self.auto_resume_max_attempts = diagnostic.getint(
            "auto_resume_max_attempts", 2, minval=1, maxval=5)
        self.auto_resume_job_max_attempts = diagnostic.getint(
            "auto_resume_job_max_attempts", 10, minval=1, maxval=100)
        self.auto_resume_verify_windows = diagnostic.getint(
            "auto_resume_verify_windows", 3, minval=1)
        self.recovery_verify_timeout = diagnostic.getfloat("recovery_verify_timeout", 60.0, above=0.0)
        self.first_layer_z_max_total = z_adjust.getfloat(
            "first_layer_z_max_total", 0.15, above=0.0, maxval=0.2)
        self._recovery = Recovery()
        self.auto_resume_reset_s = diagnostic.getfloat("auto_resume_reset_s", 60.0, above=0.0)
        self.event_enabled = config.getboolean("event_enabled", True)
        self._event_journal = EventJournal(
            config.getfloat("event_window_s", 30.0, minval=1.0, maxval=60.0),
            config.getint("event_max_points", 512, minval=16, maxval=2048),
        )
        self._incident = IncidentContext()
        self._recovery_total = 0
        self._stable_since: float | None = None
        self._stable_last: float | None = None
        self._stable_windows = 0
        self._live_e_speed = 0.0
        self._live_e_at: float | None = None
        self._z_ownership = ZOwnership.load(config.get(
            "z_ownership_file", "~/printer_data/config/filament_force_z_ownership.json"))
        self.diagnostic_speed = diagnostic.getfloat("speed", 3.0, minval=0.5, maxval=6.0)
        self.diagnostic_max_sample_gap_s = diagnostic.getfloat(
            "diagnostic_max_sample_gap_s", 0.05, above=0.0)
        self.diagnostic_healthy_windows = diagnostic.getint("healthy_windows", 3, minval=1)
        distance = diagnostic.getfloat("extrusion_distance", 0.0, minval=0.0, maxval=100.0)
        if self.diagnostic_enabled and (not math.isfinite(distance) or distance <= 0.0):
            raise config.error("filament_force: [filament_force_diagnostic] requires a "
                               "qualified positive extrusion_distance")
        self.diagnostic_max_extrusion = distance
        self.diagnostic_timeout = diagnostic.getfloat("timeout", 60.0, above=0.0, maxval=180.0)
        self._continuous_diag: ContinuousEvidence | None = None
        self._diag = FreeAirDiagnostic()
        self._diag_attempted = False
        self._diag_trip_source = ""
        self._diag_first_layer = False
        self.sensor_name: str = config.get("sensor", "load_cell_probe")
        self.extruder_name: str = config.get("extruder", "extruder")
        self.continuous_detection: bool = config.getboolean(
            "continuous_detection", True
        )
        self.detection_length: float = config.getfloat(
            "detection_length", 7.0, above=0.0
        )
        self.min_e_speed: float = config.getfloat("min_e_speed", 0.5, above=0.0)
        self.rolling_window: float = config.getfloat("rolling_window", 0.05, above=0.0)
        self.baseline_time: float = config.getfloat("baseline_time", 0.15, above=0.0)
        self.baseline_max_span_g = config.getfloat("baseline_max_span_g", 100.0, above=0.0)
        self.sensor_timeout_s = config.getfloat("sensor_timeout_s", 2.0, above=0.0)
        self.sample_max_age_s = config.getfloat("sample_max_age_s", 1.0, above=0.0)
        self.window_max_sample_gap_s = config.getfloat("window_max_sample_gap_s", 0.05, above=0.0)
        self.window_min_samples = config.getint("window_min_samples", 5, minval=2)
        self._last_force_sample_time: float | None = None
        self._window_quality = "unknown"
        self._invalid_windows = 0
        self._sample_health = SampleHealth()
        self.tare_duration = config.getfloat("tare_duration", 1.0, above=0.0, maxval=5.0)
        self.tare_reference_g: float | None = config.getfloat("tare_reference_g", None)
        self.tare_reference_tolerance_g = config.getfloat(
            "tare_reference_tolerance_g", 100.0, above=0.0)
        if ((self.tare_reference_g is not None and not math.isfinite(self.tare_reference_g))
                or not math.isfinite(self.tare_reference_tolerance_g)):
            raise config.error("filament_force: tare reference and tolerance must be finite")
        self._tare_capture: TareCapture | None = None
        self._tare_job: tuple[str, float] | None = None
        self.protection_pause_timeout_s = config.getfloat(
            "protection_pause_timeout_s", self.sensor_timeout_s, above=0.0)
        if not math.isfinite(self.protection_pause_timeout_s):
            raise config.error("filament_force: protection_pause_timeout_s must be finite")
        self._watchdog_started: float | None = None
        self._protection_queued = False
        self._protection_generation: int | None = None
        self._protection_queued_at: float | None = None
        self._protection_escalated = False
        self._protection_fault = ""
        self._diagnostic_stop_queued = False
        self._diagnostic_stop_generation: int | None = None
        self.diagnostic_shutdown_on_limit = diagnostic.getboolean(
            "diagnostic_shutdown_on_limit", False)
        self._resume_capture: FreeAirDiagnostic | None = None
        self.min_delta_g: float = config.getfloat("min_delta_g", 15.0, above=0.0)
        self.high_sigma: float = config.getfloat("high_sigma", 4.0, above=0.0)
        self.model_learning = config.getboolean("model_learning", True)
        self.runout_detection = config.getboolean("runout_detection", True)
        self.sigma_jam: bool = config.getboolean("sigma_jam", True)
        self.drop_ratio: float = config.getfloat(
            "drop_ratio", 0.35, minval=0.0, maxval=1.0
        )
        self.runout_max_level_g: float = config.getfloat(
            "runout_max_level_g", 80.0, minval=0.0
        )
        self.confirm_windows: int = config.getint("confirm_windows", 3, minval=1)
        if self.diagnostic_enabled:
            # With speed matching, the configured speed is the fastest possible attempt.
            try:
                diagnostic_controller.validate_diagnostic_move(self, self.diagnostic_speed)
            except ValueError as exc:
                raise config.error(f"[filament_force_diagnostic]: {exc}") from exc
        self.confirm_max_gap_s: float = config.getfloat("confirm_max_gap_s", 30.0, above=0.0)
        self.recover_windows: int = config.getint("recover_windows", 2, minval=1)
        self.history_n: int = config.getint("history_n", 16, minval=5)
        self.min_learn_windows: int = config.getint("min_learn_windows", 5, minval=2)
        self.oh_shit_force: float = config.getfloat("oh_shit_force", 4000.0, above=0.0)
        self.jam_dwell_s: float = config.getfloat("jam_dwell_s", 0.15, above=0.0)
        self.poll_interval: float = (
            config.getint("poll_interval_ms", 250, minval=50, maxval=2000) / 1000.0
        )
        self.probe_retract_mm: float = config.getfloat(
            "probe_retract_mm", 3.0, above=0.0
        )
        self.probe_extra_prime_mm: float = config.getfloat(
            "probe_extra_prime_mm", 0.2, minval=0.0
        )
        self.probe_spike_g: float = config.getfloat("probe_spike_g", 50.0, above=0.0)
        self.probe_feedrate: float = config.getfloat("probe_feedrate", 30.0, above=0.0)
        self.quiet: bool = config.getboolean("quiet", False)
        self.idle_reset_s: float = config.getfloat("idle_reset_s", 0.3, above=0.0)
        self.min_learn_s: float = config.getfloat("min_learn_s", 1.5, minval=0.0)
        self.debug_log: bool = config.getboolean("debug_log", False)
        self.model_persistence: bool = config.getboolean("model_persistence", True)
        self.model_file: str = config.get(
            "model_file", "~/printer_data/config/filament_force_model.json"
        )
        self.model_profile: str = config.get("model_profile", "default")
        self.model_save_interval: float = config.getfloat(
            "model_save_interval", 60.0, above=0.0
        )
        self.model_store = ModelStore(self.model_file, profile=self.model_profile)
        self._model_writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ff-model")
        self._model_future: Future[None] | None = None
        self._model_result_timer: Any | None = None
        self._model_snapshot_at: str | None = None
        self._model_saved_at: str | None = None
        self._model_save_error: str | None = None
        self._model_save_checkpoint = False
        self._model_dirty = False
        self._restored_bins: dict[tuple[int, int], int] = {}
        self._model_load_state = "disabled"
        try:
            self.speed_bin_edges: tuple[float, ...] = (
                force_model.normalise_speed_bin_edges(
                    config.getfloatlist(
                        "speed_bins", force_model.DEFAULT_SPEED_BIN_EDGES
                    )
                )
            )
        except ValueError as exc:
            raise config.error(f"filament_force: {exc}")

        self.enabled: bool = self.continuous_detection
        self.active_tool: int = -1
        self.books: dict[int, detection_policy.ToolForceBook] = {}
        self.suppress: bool = False
        self._armed: bool = False
        self._load_cell: LoadCell | None = None
        self._extruder: Any | None = None
        self._estimated_print_time: Any | None = None
        self._last_e_pos: float | None = None
        self._last_e_time: float | None = None
        self._window = force_signal.EWindowAccumulator(
            detection_length=self.detection_length,
            rolling_window_s=self.rolling_window,
        )
        self._force_ref: float = 0.0
        self._force_ref_locked: bool = False
        self._seen_forward_e: bool = False
        self._last_force: float = 0.0
        self._e_idle_since: float | None = None
        self._last_idle_s: float = 0.0
        self._after_idle: bool = False
        self._unretract_remaining: float = 0.0
        self._jam_above_since: float | None = None
        self._primary_absolute = make_absolute(AbsoluteForceConfig(
            self.oh_shit_force, self.jam_dwell_s, self.window_max_sample_gap_s))
        self._primary_statistical: dict[int, ConfiguredWindowStrategy] = {}
        self._triggering: bool = False
        self._poll_timer: Any | None = None
        self._preflight_active = False
        self._client_attached: bool = False
        self._last_level_g: float = 0.0
        self._last_e_speed: float = 0.0
        self._last_bin: int = 0
        self.last_msg: str = ""
        self.last_trip: TripKind | None = None
        self._spike = SpikeCheck()
        self._cal = OhShitCal()
        self._test_runout: bool = False

        if self.model_persistence:
            self._load_model_store()

        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.printer.register_event_handler("print_stats:reset", self._handle_job_reset)
        self.printer.register_event_handler("print_stats:start_printing", self._sync_tare_job)
        self.printer.register_event_handler("klippy:shutdown", self._handle_model_shutdown)
        self.printer.register_event_handler("klippy:disconnect", self._handle_model_disconnect)
        for event in (
            "print_stats:complete_printing",
            "print_stats:error_printing",
            "print_stats:cancelled_printing",
        ):
            self.printer.register_event_handler(event, self._handle_job_reset)
        self.printer.register_event_handler(
            "idle_timeout:printing", self._handle_printing
        )
        self.printer.register_event_handler(
            "idle_timeout:ready", self._handle_not_printing
        )
        self.printer.register_event_handler(
            "idle_timeout:idle", self._handle_not_printing
        )

        self._recorder = (Recorder(self, config.getsection("filament_force_recording"))
                          if config.has_section("filament_force_recording") else None)
        self._register_jam_action(config)
        self.gcode.register_command(
            "FILAMENT_FORCE_PREFLIGHT", self.cmd_FILAMENT_FORCE_PREFLIGHT,
            desc="Check fresh force samples before warm-up and read the SD layer count",
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_TARE", self.cmd_FILAMENT_FORCE_TARE,
            desc="Lock a qualified hot stationary software tare before printing",
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_Z_ACK", self.cmd_FILAMENT_FORCE_Z_ACK,
            desc="Acknowledge manually reconciled previous Z correction while idle",
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_DIAG_READY", self.cmd_FILAMENT_FORCE_DIAG_READY,
            desc="Acknowledge safe floating nozzle after pre-diagnosis strategy",
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_SET",
            self.cmd_FILAMENT_FORCE_SET,
            desc=self.cmd_FILAMENT_FORCE_SET_help,
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_DIAGNOSE", self.cmd_FILAMENT_FORCE_DIAGNOSE,
            desc=self.cmd_FILAMENT_FORCE_DIAGNOSE_help,
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_QUERY",
            self.cmd_FILAMENT_FORCE_QUERY,
            desc=self.cmd_FILAMENT_FORCE_QUERY_help,
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_SET_TOOL",
            self.cmd_FILAMENT_FORCE_SET_TOOL,
            desc=self.cmd_FILAMENT_FORCE_SET_TOOL_help,
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_RESET",
            self.cmd_FILAMENT_FORCE_RESET,
            desc=self.cmd_FILAMENT_FORCE_RESET_help,
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_PAUSE", self.cmd_FILAMENT_FORCE_PAUSE,
            desc="Request a separate filament_force fault pause",
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_IGNORE_JAM", self.cmd_FILAMENT_FORCE_IGNORE_JAM,
            desc="Disable absolute and statistical jam detection through UNTIL_LAYER=1..3 (0 cancels)",
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_RESUME",
            self.cmd_FILAMENT_FORCE_RESUME,
            desc=self.cmd_FILAMENT_FORCE_RESUME_help,
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_SUPPRESS",
            self.cmd_FILAMENT_FORCE_SUPPRESS,
            desc=self.cmd_FILAMENT_FORCE_SUPPRESS_help,
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_CHECK_SPIKE",
            self.cmd_FILAMENT_FORCE_CHECK_SPIKE,
            desc=self.cmd_FILAMENT_FORCE_CHECK_SPIKE_help,
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_TEST_RUNOUT",
            self.cmd_FILAMENT_FORCE_TEST_RUNOUT,
            desc=self.cmd_FILAMENT_FORCE_TEST_RUNOUT_help,
        )
        self.gcode.register_command(
            "FILAMENT_FORCE_CAL_OH_SHIT",
            self.cmd_FILAMENT_FORCE_CAL_OH_SHIT,
            desc=self.cmd_FILAMENT_FORCE_CAL_OH_SHIT_help,
        )
        self.gcode.register_command(
            "_FILAMENT_FORCE_PROBE_F1",
            self.cmd__FILAMENT_FORCE_PROBE_F1,
        )
        self.gcode.register_command(
            "_FILAMENT_FORCE_PROBE_DONE",
            self.cmd__FILAMENT_FORCE_PROBE_DONE,
        )
        self.gcode.register_command(
            "_FILAMENT_FORCE_CAL_OH_SHIT_GO",
            self.cmd__FILAMENT_FORCE_CAL_OH_SHIT_GO,
        )
        self.gcode.register_command(
            "_FILAMENT_FORCE_CAL_OH_SHIT_DONE",
            self.cmd__FILAMENT_FORCE_CAL_OH_SHIT_DONE,
        )

    def _ff_log(self, ev: str, fields: dict[str, object]) -> None:
        # klippy.log only. Never respond_info: window/skip fire every
        # detection_length mm and flood Moonraker/Mainsail (Timer too close).
        if not self.debug_log:
            return
        logging.info(_ff_line(ev, fields))

    def _log_info(self, msg: str, *, ok: bool = False) -> None:
        """Console log. In quiet mode, skip ok / routine messages."""
        self.last_msg = msg
        if self.quiet and ok:
            return
        self.gcode.respond_info(msg)

    def _band(self, hist: detection_policy.ToolForceHistory) -> BandResult:
        stats = hist.mean_stdev()
        return detection_policy.score_level(
            hist.last_level,
            stats.mean,
            stats.stdev,
            high_sigma=self.high_sigma,
            min_delta_g=self.min_delta_g,
            drop_ratio=self.drop_ratio,
            runout_max_level_g=self.runout_max_level_g,
        )

    def _book_for(self, tool: int) -> detection_policy.ToolForceBook:
        key = tool if tool >= 0 else -1
        book = self.books.get(key)
        if book is None:
            book = detection_policy.ToolForceBook(
                n_bins=force_model.speed_bin_count(self.speed_bin_edges),
                history_n=self.history_n,
                min_learn_windows=self.min_learn_windows,
            )
            self.books[key] = book
        return book

    def _detection_summary(self) -> str:
        return (
            f"enabled={'on' if self.enabled else 'off'}"
            f" armed={'yes' if self._armed else 'no'}"
            f" suppress={'yes' if self.suppress else 'no'}"
            f" sensor={self.sensor_name}:{'ready' if self._load_cell is not None else 'unavailable'}"
            f" model_learning={'on' if self.model_learning else 'off'}"
            f" runout_detection={'on' if self.runout_detection else 'off'}"
            f" sigma_jam={'on' if self.sigma_jam else 'off'}"
            f" oh_shit_force={self.oh_shit_force:.1f}g"
        )

    def _handle_ready(self) -> None:
        fault_controller.install_resume_router(self)
        try:
            sensor = self.printer.lookup_object(self.sensor_name)
            self._load_cell = _resolve_load_cell(sensor)
        except Exception as exc:
            self.last_msg = f"load cell resolve failed: {exc}"
            self._load_cell = None
        self._extruder = self.printer.lookup_object(self.extruder_name, None)
        if self.printer.lookup_object("print_stats", None) is not None:
            tare_controller.PrintExtrusionGuard(self)
        mcu = self.printer.lookup_object("mcu", None)
        if mcu is not None:
            self._estimated_print_time = mcu.estimated_print_time
        if self.model_persistence:
            self.reactor.register_timer(
                self._model_save_event,
                self.reactor.monotonic() + self.model_save_interval,
            )
            self._model_result_timer = self.reactor.register_timer(
                self._model_result_event, self.reactor.NEVER
            )
            if self._model_future is not None:
                self.reactor.update_timer(self._model_result_timer, self.reactor.NOW)
        self._poll_timer = self.reactor.register_timer(
            self._poll_event, self.reactor.NEVER
        )
        self.reactor.register_timer(self._protection_watchdog, self.reactor.NOW)
        # Moonraker subscribes to G-code output after Klipper becomes ready.
        self.reactor.register_callback(
            self._announce_ready, self.reactor.monotonic() + 2.0
        )

    def _announce_ready(self, eventtime: float) -> None:
        del eventtime
        if not self.quiet or self._load_cell is None:
            self.gcode.respond_info(
                f"filament_force: {self._detection_summary()}\n"
                f"model_state={self._model_load_state} {self._model_summary()}"
            )

    def _handle_printing(self, print_time: float) -> None:
        del print_time
        if not self.enabled or self._load_cell is None:
            return
        self._arm()

    def _handle_not_printing(self, print_time: float) -> None:
        del print_time
        self._disarm()
        self._clear_pending_unless_paused()

    def _clear_pending_unless_paused(self) -> None:
        if self._recovery.state is not RecoveryState.MONITORING:
            return
        print_stats = self.printer.lookup_object("print_stats", None)
        if print_stats is None:
            self.actions.clear_pending()
            return
        state = print_stats.get_status(self.reactor.monotonic()).get("state", "")
        if state != "paused":
            self.actions.clear_pending()

    def _arm(self) -> None:
        # idle_timeout:printing also fires for homing and mesh moves.
        if not self.enabled or not self._force_ref_locked:
            return
        # G1 E from CHECK_SPIKE / CAL_OH_SHIT trips idle_timeout:printing.
        # Arming here would abort the routine that caused the motion.
        if self._cal.active or self._spike.active or self._diag.active:
            return
        if self._armed or self._load_cell is None or self._poll_timer is None:
            return
        self._armed = True
        self._last_e_pos = None
        self._last_e_time = None
        self._window.reset()
        if hasattr(self, "_event_journal"):
            self._event_journal.clear_trace()
        self._jam_above_since = None
        self._last_force = 0.0
        self._e_idle_since = None
        self._last_idle_s = 0.0
        self._after_idle = False
        self._unretract_remaining = 0.0
        self._spike.abort()
        self._cal.abort()
        if self._recovery.state is RecoveryState.MONITORING:
            self.actions.clear_pending()
        if not self._client_attached:
            self._load_cell.add_client(self._force_client)
            self._client_attached = True
        self.reactor.update_timer(self._poll_timer, self.reactor.NOW)

    def _disarm(self) -> None:
        self._reset_stability()
        self._armed = False
        self._test_runout = False
        if self._poll_timer is not None:
            self.reactor.update_timer(self._poll_timer, self.reactor.NEVER)

    def _force_client(self, msg: object) -> bool:
        # Kalico drops a callback when it returns False. Keep the registration
        # flag until that batch so a rapid restart cannot subscribe twice.
        if not (self._armed or self._preflight_active or self._tare_capture is not None
                or self._resume_capture is not None or self._diag.active
                or self._spike.active or self._cal.active
                or getattr(self, "_continuous_diag", None) is not None
                or (self.enabled and self._force_ref_locked and self._tare_job is not None)):
            self._client_attached = False
            return False
        now = self.reactor.monotonic()
        samples = force_signal.iter_load_cell_samples(msg)
        clock = self._estimated_print_time
        estimated = clock(now) if clock is not None else None
        fresh = [sample for sample in samples if self._sample_health.note(
            sample.timestamp, now, estimated=estimated, max_age_s=self.sample_max_age_s)]
        recorder = getattr(self, "_recorder", None)
        if recorder is None or not recorder.active:
            return self._dispatch_force(samples, fresh, now, None)
        used: set[float] = set()
        try:
            return self._dispatch_force(samples, fresh, now, used)
        finally:
            recorder.capture(msg, now, fresh, used)

    def _dispatch_force(self, samples: list[force_signal.Sample], fresh: list[force_signal.Sample],
                        now: float, used: set[float] | None) -> bool:
        tare = getattr(self, "_tare_capture", None)
        if tare is not None:
            for sample in fresh:
                tare.note(sample)
            return True
        capture = self._resume_capture
        if capture is not None:
            for sample in samples:
                capture.note(sample)
            if capture.limit_hit:
                self._queue_diagnostic_shutdown(capture)
            return True
        continuous = getattr(self, "_continuous_diag", None)
        if continuous is not None:
            try:
                if not self._diagnostic_ready(self._diag_generation) or not self._diag.active:
                    continuous.invalidate()
            except Exception:
                continuous.invalidate()
                logging.exception("filament_force continuous diagnostic context check failed")
            for sample in fresh:
                try:
                    if continuous.generation is not None and continuous.generation != self._diag_generation:
                        continuous.invalidate()
                        break
                    position = float("nan")
                    try:
                        if self._extruder is not None:
                            position = float(self._extruder.find_past_position(sample.timestamp))
                    except Exception:
                        # Still feed the sample to the model-free protection.
                        logging.debug("filament_force diagnostic E history unavailable", exc_info=True)
                    continuous.note(sample, position)
                    if continuous.result is Diagnosis.FORCE_LIMIT and not continuous.limit_reported:
                        continuous.limit_reported = True
                        self._publish_event("diagnosis_force_limit",
                            source="absolute_force", force_g=abs(sample.force - continuous.session.reference),
                            force_limit_g=self._diag.limit_g, extruded_mm=continuous.extruded_mm,
                            commanded_extrusion_mm=continuous.max_extrusion,
                            immediate_cancel_supported=False, action="remain_paused",
                            diagnostic_window=continuous.journal.trace(continuous.session.reference))
                except Exception:
                    continuous.invalidate()
                    logging.exception("filament_force continuous diagnostic evidence failed")
                    break
            return True
        if self._diag.active:
            for sample in samples:
                self._diag.note(sample)
            if self._diag.limit_hit:
                self._queue_diagnostic_shutdown(self._diag)
            return True
        in_probe = self._spike.active or self._cal.active
        if not self._armed and not in_probe:
            return True
        if self.suppress and not in_probe:
            return True
        if self._triggering and not in_probe:
            return True
        for sample in fresh:
            after = getattr(self, "_online_z_after", None)
            if not in_probe and after is not None and sample.timestamp <= after:
                continue
            if (self._last_force_sample_time is not None
                    and sample.timestamp - self._last_force_sample_time > self.window_max_sample_gap_s):
                self._jam_above_since = None
            self._last_force_sample_time = sample.timestamp
            self._last_force = sample.force
            if getattr(self, "event_enabled", False) and not in_probe and not self.actions.pending_recheck:
                self._event_journal.note(sample)
            if self._cal.active:
                self._cal.note(sample.force)
                continue
            self._spike.note_force(sample.force)
            # NB: poll_interval_ms lag (default 250ms) before idle is
            # visible here. Hops shorter than that still mix in. Do not
            # include samples once poll has marked E idle - time-average
            # of travel/accel would look like runout or jam.
            if (
                not self._spike.active
                and getattr(self, "_online_z", None) is None
                and self._unretract_remaining <= 0.0
                and self._e_idle_since is None
            ):
                self._window.add_force(sample)
                if used is not None and self._window.active:
                    used.add(sample.timestamp)
            protection_controller.observe_hard_force(self, sample)
        return True

    def _extruder_pos(self, eventtime: float) -> float | None:
        if self._extruder is None or self._estimated_print_time is None:
            return None
        print_time = self._estimated_print_time(eventtime)
        return float(self._extruder.find_past_position(print_time))

    def _note_idle(self, eventtime: float) -> None:
        self._live_e_speed = 0.0
        self._live_e_at = None
        if self._e_idle_since is None:
            self._e_idle_since = eventtime
        idle_s = eventtime - self._e_idle_since
        self._last_idle_s = idle_s
        if idle_s > self.idle_reset_s:
            self._after_idle = True
        self._window.note_idle(idle_s, self.idle_reset_s)

    def _poll_event(self, eventtime: float) -> float:
        next_time = eventtime + self.poll_interval
        if (
            not self._armed
            or not self.enabled
            or self.suppress
            or self._triggering
            or self._spike.active
            or self._cal.active
            or self._diag.active
            or getattr(self, "_online_z", None) is not None
            or self._recovery.state is RecoveryState.RESUMING
            or self.actions.pending_recheck
        ):
            return next_time
        e_pos = self._extruder_pos(eventtime)
        if e_pos is None:
            return next_time
        if self._last_e_pos is None or self._last_e_time is None:
            self._last_e_pos = e_pos
            self._last_e_time = eventtime
            return next_time
        de = e_pos - self._last_e_pos
        dt = max(eventtime - self._last_e_time, 1e-6)
        self._last_e_pos = e_pos
        self._last_e_time = eventtime

        de, self._unretract_remaining, reset_win = force_signal.gate_unretract(
            de, self._unretract_remaining
        )
        if reset_win:
            self._window.reset()
            if self._e_idle_since is None:
                self._e_idle_since = eventtime
            return next_time
        if de <= 0.0:
            self._note_idle(eventtime)
            return next_time

        e_speed = de / dt
        self._live_e_speed = e_speed
        self._live_e_at = eventtime
        if e_speed < self.min_e_speed:
            self._note_idle(eventtime)
            return next_time

        if self._e_idle_since is not None:
            self._last_idle_s = eventtime - self._e_idle_since
            if self._last_idle_s > self.idle_reset_s:
                self._after_idle = True
            self._window.note_idle(self._last_idle_s, self.idle_reset_s)
        self._e_idle_since = None
        if not self._force_ref_locked:
            # Fallback for moves issued directly to the toolhead, outside G-code.
            if self.actions.is_printing():
                self._seen_forward_e = True
                protection_controller.queue_protection(self, eventtime, "force baseline unavailable")
            return next_time
        self._seen_forward_e = True

        completed = self._window.add_forward_e(
            de,
            self._force_ref,
            e_speed=e_speed,
            eventtime=eventtime,
        )
        if completed is None:
            return next_time
        raw_g = completed.level
        if not math.isfinite(raw_g) or not math.isfinite(completed.e_speed):
            return next_time
        if not protection_controller.qualify_window(self, completed, eventtime):
            return next_time
        self._last_level_g = raw_g
        self._last_e_speed = completed.e_speed
        bin_i = force_model.speed_bin_index(
            completed.e_speed, self.speed_bin_edges
        )
        self._last_bin = bin_i
        short_bead = is_short_bead(
            completed.t_win,
            after_idle=self._after_idle,
            min_learn_s=self.min_learn_s,
        )
        self._after_idle = False

        book = self._book_for(self.active_tool)
        layers = getattr(self, "_layers", None)
        clock = self._estimated_print_time
        print_time = clock(eventtime) if layers is not None and clock is not None else None
        layer = (layers.window(clock(eventtime - completed.t_win - self.poll_interval), print_time)
                 if layers is not None and clock is not None and print_time is not None else None)
        if getattr(self, "event_enabled", False):
            self._event_journal.windows.append({
                "host_monotonic_s": eventtime, "layer": layer, "duration_s": completed.t_win,
                "e_speed_mm_s": completed.e_speed, "force_g": raw_g,
                "bin": bin_i, "short_bead": short_bead,
                "sample_count": completed.sample_count,
                "max_sample_gap_s": completed.max_sample_gap_s,
                "sample_span_s": completed.sample_span_s, "quality_state": self._window_quality,
            })
        if self._recovery.state is RecoveryState.VERIFYING:
            if not short_bead:
                self._verify_recovery_window(book, bin_i, raw_g, completed.e_speed, eventtime)
            return next_time
        hist = book.bin_hist(bin_i)
        bin_was_learned = hist.learned
        runout_was_learned = book.runout.learned
        verifying = getattr(self, "_online_z_healthy", None)
        context = OperatingContext(
            tool=self.active_tool if self.active_tool >= 0 else -1,
            eventtime=eventtime, extrusion_speed=completed.e_speed,
            short_bead=short_bead, layer=layer,
            # Learning still requires a single known layer for the whole window.
            # For jam detection use the executed layer at the end of the window.
            ignore_jam=(layers is not None and print_time is not None
                        and layers.ignore_jam(layers.at(print_time), self.active_tool)),
            learning_allowed=(verifying is None and (layers is None or (
                layer is not None and layer >= self.learn_from_layer))),
        )
        tool_key = context.tool
        validating = (
            (tool_key, bin_i) in self._restored_bins
            or (tool_key, -1) in self._restored_bins
        )
        config = primary_statistical(self)
        # Books and pending dictionaries can be replaced by runtime SET/reset.
        strategies = getattr(self, "_primary_statistical", None)
        if strategies is None:
            strategies = self._primary_statistical = {}
        strategy = strategies.get(tool_key)
        if (strategy is None or strategy.source.book is not book
                or strategy.source.pending is not self._restored_bins
                or strategy.source.edges != self.speed_bin_edges):
            strategy = make_statistical(
                make_speed_bin_source(book, self.speed_bin_edges, self._restored_bins, tool_key),
                config, allow_learning=True,
                name=getattr(self, "statistical_strategy", "statistical_force"))
            strategies[tool_key] = strategy
        strategy.config = config
        recorder = getattr(self, "_recorder", None)
        capture = recorder.session if recorder and recorder.active else None
        before = ((hist.model.updates, book.runout.model.updates, hist.mean_stdev())
                  if capture else None)
        decision = strategy.observe_window(raw_g, context)
        if capture and before:
            bin_ok = hist.model.updates != before[0]
            runout_ok = book.runout.model.updates != before[1]
            reason = ("accepted" if bin_ok or runout_ok else
                      "disabled" if not self.model_learning else
                      "short_bead" if short_bead else
                      "verification" if verifying is not None else
                      "layer_gate" if not context.learning_allowed else
                      "validation" if validating else "history_gate")
            capture.put("learning", (
                self._window.window_id, eventtime, print_time, layer, self.active_tool,
                bin_i, completed.e_speed, raw_g, before[2].mean, before[2].stdev,
                int(bin_ok), int(runout_ok), reason,
                decision.trip.value if decision.trip else "", int(context.ignore_jam),
                hist.last_z_score))
        trip = decision.trip
        if verifying is not None and not short_bead:
            # Without a learned bin, the mandatory absolute rule still has
            # authority. Resume learning after fresh low-load print evidence.
            healthy = decision.healthy or (not bin_was_learned and not validating
                        and trip is None and raw_g < self.oh_shit_force
                        and self._jam_above_since is None)
            streak = verifying + 1 if healthy else 0
            self._online_z_healthy = None if streak >= self.recover_windows else streak
        if validating and not short_bead:
            if trip is None and any(
                self._restored_bins.get((tool_key, index)) == -self.confirm_windows
                for index in (bin_i, -1)
            ):
                self.gcode.respond_info(
                    f"filament_force: model mismatch tool={tool_key} bin={bin_i} "
                    f"force={raw_g:.1f}g; learning frozen. Check extrusion and model profile.")
            self._ff_log("model_validate", {
                "tool": tool_key, "bin": bin_i,
                "pending": len(self._restored_bins),
                "uncertain": sum(v < 0 for v in self._restored_bins.values()),
            })
        stats = hist.mean_stdev()
        skip_s = "short_bead" if short_bead else "-"
        if short_bead:
            self._ff_log(
                "skip",
                {
                    "tool": self.active_tool,
                    "reason": "short_bead",
                    "e_mm/s": f"{completed.e_speed:.2f}",
                    "t_win": f"{completed.t_win:.2f}",
                    "idle_s": f"{self._last_idle_s:.2f}",
                },
            )
        high_band = book.last_high_band
        if high_band is not None:
            kind_s = high_band.kind.value
            z_s = high_band.z_score
            mean_g = high_band.mean
            stdev_g = high_band.stdev
        else:
            kind_s = hist.last_kind.value
            z_s = hist.last_z_score
            mean_g = stats.mean
            stdev_g = stats.stdev
        streak = book.jam_streak
        learned_i = 1 if hist.learned else 0
        if trip is detection_policy.AnomalyKind.LOW:
            kind_s = "low"
            run_stats = book.runout.mean_stdev()
            mean_g = run_stats.mean
            stdev_g = run_stats.stdev
            z_s = book.runout.last_z_score
            streak = book.runout.anomalous_streak
            learned_i = 1 if book.runout.learned else 0
        self._ff_log(
            "window",
            {
                "tool": self.active_tool,
                "bin": bin_i,
                "e_mm/s": f"{completed.e_speed:.2f}",
                "raw_g": f"{raw_g:.1f}",
                "mean_g": f"{mean_g:.1f}",
                "stdev_g": f"{stdev_g:.1f}",
                "z": f"{z_s:.2f}",
                "kind": kind_s,
                "learned": learned_i,
                "streak": streak,
                "skip": skip_s,
            },
        )
        trip_kind = TripKind.from_anomaly(trip) if trip is not None else None
        if getattr(self, "event_enabled", False):
            self._event_journal.windows[-1].update(
                mean_g=mean_g, stdev_g=stdev_g, z_score=z_s,
                anomaly=kind_s, learned=bool(learned_i))
        if self._recovery.attempts:
            healthy = (not short_bead and not validating and bin_was_learned and hist.learned
                       and high_band is not None
                       and high_band.kind is detection_policy.AnomalyKind.NONE
                       and trip is None and not book.jam_suspect
                       and book.runout.anomalous_streak == 0)
            if not short_bead:
                self._note_stability(eventtime, healthy)
        self._model_dirty = True
        learned_references = []
        if hist.learned and not bin_was_learned:
            learned_references.append(f"speed_bin={bin_i} ({hist.window_count} windows)")
        if book.runout.learned and not runout_was_learned:
            learned_references.append(f"runout ({book.runout.window_count} windows)")
        if learned_references:
            self._save_model_store(checkpoint=True)
            if not self.quiet:
                refs = ", ".join(learned_references)
                self.gcode.respond_info(f"filament_force: model learned; tool={tool_key} {refs}")
        if trip_kind is None:
            return next_time
        # Trips are rare: always write klippy.log, even if debug_log is off.
        logging.info(
            _ff_line(
                "trip",
                {
                    "kind": trip_kind.value,
                    "reason": "model_validation" if validating else "band",
                    "confirm_windows": self.confirm_windows,
                    "tool": self.active_tool,
                    "bin": bin_i,
                    "raw_g": f"{raw_g:.1f}",
                    "mean_g": f"{mean_g:.1f}",
                    "e_mm/s": f"{completed.e_speed:.2f}",
                    "z": f"{z_s:.2f}",
                },
            )
        )
        detail = f"{raw_g:.0f}g"
        source = "model_validation" if validating else "band"
        observation = (TripObservation(print_time, layer, completed.e_speed, decision.expected_g)
                       if layers is not None else None)
        queue_trip(self, trip_kind, detail, source=source, force_g=raw_g,
                   observation=observation)
        return next_time

    def cmd_FILAMENT_FORCE_IGNORE_JAM(self, gcmd: GCodeCommand) -> None:
        end = gcmd.get_int("UNTIL_LAYER", minval=0, maxval=3)
        if end == 0:
            self._layers.ignore_until = 0
            gcmd.respond_info("filament_force: normal jam detection restored")
            return
        layer = self._layers.queued_layer
        if (not self.actions.pending_recheck or self.actions.pending_reason != TripKind.JAM.value
                or not self._pause_context.owned or not self._jam_action_paused()
                or self.actions.print_stats_state() != "paused"
                or self.actions.pending_tool != self.active_tool
                or self._diag.active or self._recovery.state is not RecoveryState.WAITING_DIAGNOSIS
                or self._protection_queued or self._protection_fault):
            raise gcmd.error("filament_force: requires an owned early jam pause without other faults")
        if (layer is None or self._incident_layer is None
                or not 1 <= self._incident_layer <= layer <= end):
            raise gcmd.error("filament_force: missing or out-of-range layer")
        self._layers.ignore_tool = self.active_tool
        self._layers.ignore_until = end
        gcmd.respond_info(
            f"filament_force: through layer {end}, absolute and statistical jam detection OFF. "
            "Learning settings unchanged. Monitor extrusion, then RESUME.")

    def _begin_spike_check(
        self,
        detail: str,
        *,
        retract_mm: float | None = None,
        extra_prime_mm: float | None = None,
        feedrate: float | None = None,
        spike_g: float | None = None,
    ) -> None:
        if self._spike.active or self._triggering or self._cal.active:
            self._spike.last_skip_reason = "probe_busy"
            self.gcode.respond_info(
                f"filament_force: CHECK_SPIKE skipped ({self._spike.last_skip_reason})"
            )
            return
        if spike_g is not None:
            self.probe_spike_g = spike_g
        retract = self.probe_retract_mm if retract_mm is None else retract_mm
        extra = (
            self.probe_extra_prime_mm if extra_prime_mm is None else extra_prime_mm
        )
        feed_mms = self.probe_feedrate if feedrate is None else feedrate
        prime = retract + extra
        feed = max(1.0, feed_mms) * 60.0
        self._spike.begin(detail)
        self._window.reset()
        if self._load_cell is not None and not self._client_attached:
            self._load_cell.add_client(self._force_client)
            self._client_attached = True
        self._log_info(
            f"filament_force: CHECK_SPIKE"
            f" retract={retract:.2f}mm deretract={prime:.2f}mm"
            f" spike_g={self.probe_spike_g:.1f}",
            ok=True,
        )
        script = (
            "M400\n"
            "SAVE_GCODE_STATE NAME=_FILAMENT_FORCE_PROBE\n"
            "M83\n"
            f"G1 E-{retract:.3f} F{feed:.1f}\n"
            "M400\n"
            "_FILAMENT_FORCE_PROBE_F1\n"
            f"G1 E{prime:.3f} F{feed:.1f}\n"
            "M400\n"
            "_FILAMENT_FORCE_PROBE_DONE\n"
            "RESTORE_GCODE_STATE NAME=_FILAMENT_FORCE_PROBE\n"
        )
        self.gcode.run_script_from_command(script)

    def cmd__FILAMENT_FORCE_PROBE_F1(self, gcmd: GCodeCommand) -> None:
        del gcmd
        if not self._spike.active:
            return
        self._spike.on_f1(self._last_force)

    def cmd__FILAMENT_FORCE_PROBE_DONE(self, gcmd: GCodeCommand) -> None:
        del gcmd
        if not self._spike.active:
            return
        spike = self._spike.on_done(self._last_force, self.probe_spike_g)
        delta = self._spike.last_delta_g
        if spike:
            self._log_info(
                f"filament_force CHECK_SPIKE: spike delta={delta:.1f}g"
                f" (f1={self._spike.last_f1_g:.1f} peak={self._spike.last_peak_g:.1f}"
                f" f2={self._spike.last_f2_g:.1f}) - filament present",
                ok=True,
            )
        else:
            self._log_info(
                f"filament_force CHECK_SPIKE: no spike delta={delta:.1f}g"
                f" (f1={self._spike.last_f1_g:.1f} peak={self._spike.last_peak_g:.1f}"
                f" f2={self._spike.last_f2_g:.1f} spike_g={self.probe_spike_g:.1f})"
            )

    cmd_FILAMENT_FORCE_CHECK_SPIKE_help = (
        "On-demand presence probe: retract/deretract and score force spike. "
        "FILAMENT_FORCE_CHECK_SPIKE [SPIKE_G=] [RETRACT=] [EXTRA_PRIME=] "
        "[FEEDRATE=]. Sets last_probe_spike; does not trip runout."
    )

    def cmd_FILAMENT_FORCE_CHECK_SPIKE(self, gcmd: GCodeCommand) -> None:
        spike = gcmd.get_float("SPIKE_G", None, above=0.0)
        retract = gcmd.get_float("RETRACT", None, above=0.0)
        extra = gcmd.get_float("EXTRA_PRIME", None, minval=0.0)
        feed = gcmd.get_float("FEEDRATE", None, above=0.0)
        self._begin_spike_check(
            "manual CHECK_SPIKE",
            retract_mm=retract,
            extra_prime_mm=extra,
            feedrate=feed,
            spike_g=spike,
        )

    cmd_FILAMENT_FORCE_TEST_RUNOUT_help = (
        "Heat, retract, then extrude enough forward E for a runout report. "
        "FILAMENT_FORCE_TEST_RUNOUT RETRACT=<mm> TEMP=<c> [SPEED=<mm/s>] "
        "[RETRACT_SPEED=<mm/s>]. Idle: console only (Klipper will not PAUSE)."
    )

    def cmd_FILAMENT_FORCE_TEST_RUNOUT(self, gcmd: GCodeCommand) -> None:
        retract = gcmd.get_float("RETRACT", above=0.0)
        temp = gcmd.get_float("TEMP", above=0.0)
        speed = gcmd.get_float("SPEED", 4.0, above=0.0)
        retract_speed = gcmd.get_float("RETRACT_SPEED", 30.0, above=0.0)
        if not self.enabled:
            raise gcmd.error("filament_force: TEST_RUNOUT needs ENABLE=1")
        if self.suppress:
            raise gcmd.error("filament_force: TEST_RUNOUT refused (suppress on)")
        if self._spike.active or self._triggering or self.actions.pending_recheck or self._cal.active:
            raise gcmd.error("filament_force: TEST_RUNOUT refused (busy)")
        if self._load_cell is None:
            raise gcmd.error("filament_force: TEST_RUNOUT refused (no load cell)")
        if not self._force_ref_locked:
            raise gcmd.error("filament_force: TEST_RUNOUT requires a qualified hot tare")
        if not self._armed:
            self._arm()
        forward = force_signal.forward_e_for_test_runout(
            retract, self.detection_length, self.confirm_windows
        )
        retract_f = retract_speed * 60.0
        forward_f = speed * 60.0
        self._ff_log(
            "test_runout",
            {
                "tool": self.active_tool,
                "retract": f"{retract:.2f}",
                "forward_mm": f"{forward:.2f}",
                "speed": f"{speed:.2f}",
                "retract_speed": f"{retract_speed:.2f}",
                "temp": f"{temp:.0f}",
            },
        )
        sensor = self.extruder_name
        script = (
            f"M104 S{temp:.0f}\n"
            f"TEMPERATURE_WAIT SENSOR={sensor} MINIMUM={temp:.0f}\n"
            "SAVE_GCODE_STATE NAME=_FILAMENT_FORCE_TEST_RUNOUT\n"
            "M83\n"
            f"G1 E-{retract:.3f} F{retract_f:.1f}\n"
            "M400\n"
            f"G1 E{forward:.3f} F{forward_f:.1f}\n"
            "M400\n"
            "RESTORE_GCODE_STATE NAME=_FILAMENT_FORCE_TEST_RUNOUT\n"
        )
        self._test_runout = True
        self.gcode.run_script_from_command(script)

    cmd_FILAMENT_FORCE_CAL_OH_SHIT_help = (
        "Cool the hotend, then extrude into the cold melt zone and set "
        "oh_shit_force from the jam peak. "
        "FILAMENT_FORCE_CAL_OH_SHIT [MAX_TEMP=50] [EXTRUDE=8] [SPEED=2] "
        "[MARGIN=0.5] [APPLY=0|1]"
    )

    def cmd_FILAMENT_FORCE_CAL_OH_SHIT(self, gcmd: GCodeCommand) -> None:
        max_temp = gcmd.get_float("MAX_TEMP", 50.0, above=0.0)
        extrude = gcmd.get_float("EXTRUDE", 8.0, above=0.0)
        speed = gcmd.get_float("SPEED", 2.0, above=0.0)
        margin = gcmd.get_float("MARGIN", 0.5, above=0.0, maxval=1.0)
        apply = bool(gcmd.get_int("APPLY", 1, minval=0, maxval=1))
        if self.suppress:
            raise gcmd.error("filament_force: CAL_OH_SHIT refused (suppress on)")
        if self._spike.active or self._triggering or self.actions.pending_recheck:
            raise gcmd.error("filament_force: CAL_OH_SHIT refused (busy)")
        if self._cal.active:
            raise gcmd.error("filament_force: CAL_OH_SHIT refused (already running)")
        if self._load_cell is None:
            raise gcmd.error("filament_force: CAL_OH_SHIT refused (no load cell)")
        if not self._client_attached:
            self._load_cell.add_client(self._force_client)
            self._client_attached = True
        self._cal.begin(margin=margin, apply=apply)
        self._window.reset()
        dwell_ms = max(400, int(self.baseline_time * 1000.0) + 250)
        feed = max(1.0, speed) * 60.0
        relieve = min(2.0, extrude)
        sensor = self.extruder_name
        gcmd.respond_info(
            f"filament_force: cooling to {max_temp:.0f}C, then cold-extrude "
            f"{extrude:.1f}mm at {speed:.1f}mm/s"
        )
        script = (
            "M104 S0\n"
            f"TEMPERATURE_WAIT SENSOR={sensor} MAXIMUM={max_temp:.0f}\n"
            "M400\n"
            "SAVE_GCODE_STATE NAME=_FILAMENT_FORCE_CAL_OH_SHIT\n"
            "M83\n"
            f"G4 P{dwell_ms}\n"
            "_FILAMENT_FORCE_CAL_OH_SHIT_GO\n"
            f"G1 E{extrude:.3f} F{feed:.1f}\n"
            "M400\n"
            "_FILAMENT_FORCE_CAL_OH_SHIT_DONE\n"
            f"G1 E-{relieve:.3f} F{feed:.1f}\n"
            "M400\n"
            "RESTORE_GCODE_STATE NAME=_FILAMENT_FORCE_CAL_OH_SHIT\n"
        )
        restore_cold = allow_cold_extrude(
            getattr(self._extruder, "get_heater", lambda: None)()
            if self._extruder
            else None
        )
        try:
            # Nested under this command. run_script re-locks the gcode mutex
            # and hangs the printer.
            self.gcode.run_script_from_command(script)
        except Exception:
            self._cal.abort()
            raise
        finally:
            restore_cold()
        if self._cal.active:
            self._cal.abort()
            self._cal.outcome = "filament_force: cal did not finish"
        msg = self._cal.outcome or "filament_force: cal did not finish"
        self.last_msg = msg
        gcmd.respond_info(msg)

    def cmd__FILAMENT_FORCE_CAL_OH_SHIT_GO(self, gcmd: GCodeCommand) -> None:
        if not self._cal.active or self._cal.tracking:
            return
        self._cal.start_extrude(self._last_force)
        gcmd.respond_info("filament_force: extruding")

    def cmd__FILAMENT_FORCE_CAL_OH_SHIT_DONE(self, gcmd: GCodeCommand) -> None:
        del gcmd
        if not self._cal.active:
            self._cal.outcome = (
                "filament_force: cal was cancelled during the extrude"
            )
            return
        apply = self._cal.apply
        margin = self._cal.margin
        n_samples = self._cal.n_samples
        peak = self._cal.finish()
        if n_samples <= 0:
            self._cal.outcome = (
                "filament_force: no load-cell samples during the extrude"
            )
            return
        suggested = oh_shit_from_jam_peak(
            peak, self.oh_shit_force, margin=margin
        )
        if suggested is None:
            self._cal.outcome = (
                f"filament_force: peak {peak:.0f}g did not beat the current "
                f"{self.oh_shit_force:.0f}g threshold. Not changed."
            )
            return
        if not apply:
            self._cal.outcome = (
                f"filament_force: peak {peak:.0f}g suggests {suggested:.0f}g "
                f"(APPLY=0). FILAMENT_FORCE_SET OH_SHIT_FORCE={suggested:.0f}"
            )
            return
        self.oh_shit_force = suggested
        configfile = self.printer.lookup_object("configfile", None)
        if configfile is not None:
            configfile.set("filament_force", "oh_shit_force", f"{suggested:.1f}")
        self._cal.outcome = (
            f"filament_force: jam threshold {suggested:.0f}g "
            f"(peak {peak:.0f}g). SAVE_CONFIG to keep it."
        )


    cmd_FILAMENT_FORCE_DIAGNOSE_help = (
        "Free-air test after either jam pause; "
        "FILAMENT_FORCE_DIAGNOSE CLEARANCE=1"
    )

    def get_status(self, eventtime: float) -> dict[str, Any]:
        del eventtime
        book = self._book_for(self.active_tool)
        hist = book.bin_hist(self._last_bin)
        stats = hist.mean_stdev()
        high_band = book.last_high_band
        if high_band is not None:
            mean_g = high_band.mean
            stdev_g = high_band.stdev
            low_bound = high_band.low_bound
            high_bound = high_band.high_bound
            last_z = high_band.z_score
        else:
            band = self._band(hist)
            mean_g = stats.mean
            stdev_g = stats.stdev
            low_bound = band.low_bound
            high_bound = band.high_bound
            last_z = hist.last_z_score
        return {
            "recording": self._recorder.status() if self._recorder else None,
            "protection_fault": self._protection_fault,
            "ignore_jam_until_layer": self._layers.ignore_until,
            "reported_layer": self._layers.queued_layer,
            "protection_pause_timeout_s": self.protection_pause_timeout_s,
            "sensor_last_sample_age_s": self._sample_health.age(self.reactor.monotonic()),
            "window_quality": self._window_quality,
            "invalid_windows": self._invalid_windows,
            "recovery_state": self._recovery.state.value,
            "recovery_attempts": self._recovery.attempts,
            "recovery_total_attempts": self._recovery_total,
            "recovery_incident_attempts": self._recovery.incident_attempts,
            "recovery_ordinary_attempts": self._recovery.ordinary_attempts,
            "recovery_manual_attempts": self._recovery.manual_attempts,
            "recovery_job_max_attempts": self.auto_resume_job_max_attempts,
            "z_ownership": self._z_ownership.status(),
            "events": self._event_journal.status(),
            "event_manifest": event_manifest(getattr(self, "event_enabled", False)),
            "recovery_healthy_windows": self._recovery.healthy,
            "recovery_failure": self._recovery.failure,
            "recovery_last_z_score": self._recovery.last_z,
            "diagnostic_speed": self.diagnostic_speed,
            "diagnostic_match_speed": int(self.diagnostic_match_speed),
            "diagnostic_enabled": int(self.diagnostic_enabled),
            "diagnostic_active": int(self._diag.active),
            "diagnostic_result": self._diag.result.value,
            "diagnostic_pulse_means_g": [p.mean_g for p in self._diag.pulses],
            "diagnostic_pulse_peaks_g": [p.peak_g for p in self._diag.pulses],
            "diagnostic_extruded_mm": self._diag.extruded_mm,
            "diagnostic_contact_possible": int(
                self._diag.result is Diagnosis.FLOW_COMPATIBLE and self._diag_first_layer
            ),
            "model_persistence": int(self.model_persistence),
            "model_state": self._model_load_state,
            "model_file": str(self.model_store.path),
            "model_profile": self.model_profile,
            "model_save_state": self._model_save_status(),
            "model_saved_at": self._model_saved_at,
            "model_save_error": self._model_save_error,
            "sensor_ready": int(self._load_cell is not None),
            "model_pending_validation": len(self._restored_bins),
            "model_uncertain": sum(v < 0 for v in self._restored_bins.values()),
            "first_layer_z_enabled": int(self.first_layer.enabled),
            "z_adjust_first_layers": getattr(self, "z_adjust_first_layers", 1),
            "z_adjust_pending": getattr(self, "_online_z", None) is not None,
            "learn_from_layer": getattr(self, "learn_from_layer", 2),
            "first_layer_z_adjustments": self.first_layer.adjustments,
            "first_layer_z_total_mm": self.first_layer.applied_mm,
            "first_layer_z_max_adjustments": self.first_layer.max_adjustments,
            "enabled": 1 if self.enabled else 0,
            "armed": 1 if self._armed else 0,
            "suppress": 1 if self.suppress else 0,
            "active_tool": self.active_tool,
            "learned": 1 if hist.learned else 0,
            "window_count": hist.window_count,
            "last_bin": self._last_bin,
            "mean_level_g": mean_g,
            "stdev_level_g": stdev_g,
            "low_bound_g": low_bound,
            "high_bound_g": high_bound,
            "force_ref_g": self._force_ref,
            "last_force_g": self._last_force,
            "last_level_g": self._last_level_g,
            "last_e_speed": self._last_e_speed,
            "last_z_score": last_z,
            "suspect": 1 if book.jam_suspect else 0,
            "anomalous_streak": book.jam_streak,
            "confirm_windows": self.confirm_windows,
            "confirm_max_gap_s": self.confirm_max_gap_s,
            "last_trip_source": self._diag_trip_source,
            "healthy_streak": book.jam_healthy_streak,
            "last_probe_spike": self._spike.last_spike,
            "last_probe_delta_g": self._spike.last_delta_g,
            "quiet": 1 if self.quiet else 0,
            "debug_log": 1 if self.debug_log else 0,
            "drop_ratio": self.drop_ratio,
            "runout_max_level_g": self.runout_max_level_g,
            "model_learning": int(self.model_learning),
            "runout_detection": int(self.runout_detection),
            "sigma_jam": 1 if self.sigma_jam else 0,
            "oh_shit_force": self.oh_shit_force,
            "last_oh_shit_cal_peak_g": self._cal.last_peak_g,
            "pause_context": self._pause_context.status(),
            "pending_recheck": self.actions.pending_recheck,
            "pending_tool": self.actions.pending_tool,
            "last_trip": self.last_trip.value if self.last_trip is not None else "",
            "last_msg": self.last_msg,
        }

    cmd_FILAMENT_FORCE_SET_help = (
        "Set filament_force options: "
        "FILAMENT_FORCE_SET [ENABLE=0|1] "
        "[PROBE_SPIKE_G=] [PROBE_RETRACT_MM=] [PROBE_EXTRA_PRIME_MM=] "
        "[PROBE_FEEDRATE=] [QUIET=0|1] [DEBUG_LOG=0|1] "
        "[MIN_DELTA_G=] [DROP_RATIO=] [RUNOUT_MAX_LEVEL_G=] "
        "[HIGH_SIGMA=] [SIGMA_JAM=0|1] [CONFIRM_WINDOWS=] [RECOVER_WINDOWS=] "
        "[DETECTION_LENGTH=] [MIN_E_SPEED=] [OH_SHIT_FORCE=] "
        "[IDLE_RESET_S=] [MIN_LEARN_S=] [SPEED_BINS=] "
        "[HISTORY_N=] [MIN_LEARN_WINDOWS=]"
    )

    def cmd_FILAMENT_FORCE_SET(self, gcmd: GCodeCommand) -> None:
        if self._recovery.state in (RecoveryState.PREPARING, RecoveryState.DIAGNOSING, RecoveryState.RESUMING, RecoveryState.VERIFYING):
            raise gcmd.error("filament_force: cannot change model during recovery")
        old_sampling = (self.detection_length, self.min_e_speed, self.idle_reset_s, self.min_learn_s)
        enable = gcmd.get_int("ENABLE", None, minval=0, maxval=1)
        if enable is not None:
            self.enabled = bool(enable)
            if self.enabled and self.actions.in_print_job():
                self._arm()
            elif not self.enabled:
                self._disarm()

        quiet = gcmd.get_int("QUIET", None, minval=0, maxval=1)
        if quiet is not None:
            self.quiet = bool(quiet)
        debug_log = gcmd.get_int("DEBUG_LOG", None, minval=0, maxval=1)
        if debug_log is not None:
            self.debug_log = bool(debug_log)

        spike = gcmd.get_float("PROBE_SPIKE_G", None, above=0.0)
        if spike is not None:
            self.probe_spike_g = spike
        retract = gcmd.get_float("PROBE_RETRACT_MM", None, above=0.0)
        if retract is not None:
            self.probe_retract_mm = retract
        extra = gcmd.get_float("PROBE_EXTRA_PRIME_MM", None, minval=0.0)
        if extra is not None:
            self.probe_extra_prime_mm = extra
        feed = gcmd.get_float("PROBE_FEEDRATE", None, above=0.0)
        if feed is not None:
            self.probe_feedrate = feed

        min_delta = gcmd.get_float("MIN_DELTA_G", None, above=0.0)
        if min_delta is not None:
            self.min_delta_g = min_delta
        drop_ratio = gcmd.get_float("DROP_RATIO", None, minval=0.0, maxval=1.0)
        if drop_ratio is not None:
            self.drop_ratio = drop_ratio
        runout_max = gcmd.get_float("RUNOUT_MAX_LEVEL_G", None, minval=0.0)
        if runout_max is not None:
            self.runout_max_level_g = runout_max
        high_sigma = gcmd.get_float("HIGH_SIGMA", None, above=0.0)
        if high_sigma is not None:
            self.high_sigma = high_sigma
        sigma_jam = gcmd.get_int("SIGMA_JAM", None, minval=0, maxval=1)
        runout = gcmd.get_int("RUNOUT_DETECTION", None, minval=0, maxval=1)
        learning = gcmd.get_int("MODEL_LEARNING", None, minval=0, maxval=1)
        if learning is not None:
            self.model_learning = bool(learning)
        if sigma_jam is not None and self.sigma_jam != bool(sigma_jam):
            self.sigma_jam = bool(sigma_jam)
            for book in self.books.values():
                book.jam_confirmation.reset()
        if runout is not None and self.runout_detection != bool(runout):
            self.runout_detection = bool(runout)
            for book in self.books.values():
                book.runout.confirmation.reset()
        confirm = gcmd.get_int("CONFIRM_WINDOWS", None, minval=1)
        if confirm is not None:
            self.confirm_windows = confirm
        recover = gcmd.get_int("RECOVER_WINDOWS", None, minval=1)
        if recover is not None:
            self.recover_windows = recover
        det_len = gcmd.get_float("DETECTION_LENGTH", None, above=0.0)
        if det_len is not None:
            self.detection_length = det_len
            self._window.detection_length = det_len
            self._window.reset()
        min_e = gcmd.get_float("MIN_E_SPEED", None, above=0.0)
        if min_e is not None:
            self.min_e_speed = min_e
        oh_shit = gcmd.get_float("OH_SHIT_FORCE", None, above=0.0)
        if oh_shit is not None:
            self.oh_shit_force = oh_shit
        idle_reset = gcmd.get_float("IDLE_RESET_S", None, above=0.0)
        if idle_reset is not None:
            self.idle_reset_s = idle_reset
        min_learn_s = gcmd.get_float("MIN_LEARN_S", None, minval=0.0)
        if min_learn_s is not None:
            self.min_learn_s = min_learn_s

        rebuild = False
        bins_raw = gcmd.get("SPEED_BINS", None)
        if bins_raw is not None:
            try:
                edges = tuple(
                    float(part.strip())
                    for part in bins_raw.split(",")
                    if part.strip()
                )
                self.speed_bin_edges = force_model.normalise_speed_bin_edges(
                    edges
                )
            except ValueError as exc:
                raise gcmd.error(f"filament_force: {exc}")
            rebuild = True
        history_n = gcmd.get_int("HISTORY_N", None, minval=5)
        if history_n is not None:
            self.history_n = history_n
            rebuild = True
        min_learn_windows = gcmd.get_int("MIN_LEARN_WINDOWS", None, minval=2)
        if min_learn_windows is not None:
            self.min_learn_windows = min_learn_windows
            rebuild = True
        if rebuild or old_sampling != (
            self.detection_length, self.min_e_speed, self.idle_reset_s, self.min_learn_s
        ):
            self._rebuild_books()
            self._persist_reset(gcmd)
        # Any runtime parameter change is reflected in the persisted profile.
        self._model_dirty = True

        edges_s = ",".join(f"{e:g}" for e in self.speed_bin_edges)
        state = "on" if self.enabled else "off"
        gcmd.respond_info(
            f"filament_force: {state} tool={self.active_tool}\n"
            f"  drop_ratio={self.drop_ratio:.2f}"
            f" runout_max_level_g={self.runout_max_level_g:.1f}"
            f" confirm={self.confirm_windows}"
            f" recover={self.recover_windows}\n"
            f"  check_spike: spike_g={self.probe_spike_g:.1f}"
            f" retract={self.probe_retract_mm:.2f}mm"
            f" extra_prime={self.probe_extra_prime_mm:.2f}mm"
            f" feed={self.probe_feedrate:.1f}mm/s\n"
            f"  high_sigma={self.high_sigma:.1f}"
            f" model_learning={'on' if self.model_learning else 'off'}"
            f" runout_detection={'on' if self.runout_detection else 'off'}"
            f" sigma_jam={'on' if self.sigma_jam else 'off'}"
            f" detection_length={self.detection_length:.1f}mm"
            f" min_e_speed={self.min_e_speed:.2f}"
            f" oh_shit_force={self.oh_shit_force:.1f}\n"
            f"  speed_bins={edges_s}"
            f" idle_reset_s={self.idle_reset_s:.2f}"
            f" min_learn_s={self.min_learn_s:.2f}\n"
            f"  history_n={self.history_n}"
            f" min_learn_windows={self.min_learn_windows}"
            f" quiet={'on' if self.quiet else 'off'}"
            f" debug_log={'on' if self.debug_log else 'off'}"
        )

    cmd_FILAMENT_FORCE_QUERY_help = (
        "Report detection state, per-tool force bands and model persistence"
    )

    def cmd_FILAMENT_FORCE_QUERY(self, gcmd: GCodeCommand) -> None:
        tool = gcmd.get_int("TOOL", self.active_tool)
        book = self._book_for(tool)
        hist = book.bin_hist(self._last_bin)
        stats = hist.mean_stdev()
        high_band = book.last_high_band
        if high_band is not None:
            mean_g = high_band.mean
            stdev_g = high_band.stdev
            low_bound = high_band.low_bound
            high_bound = high_band.high_bound
            last_z = high_band.z_score
            last_kind = high_band.kind.value
        else:
            band = self._band(hist)
            mean_g = stats.mean
            stdev_g = stats.stdev
            low_bound = band.low_bound
            high_bound = band.high_bound
            last_z = hist.last_z_score
            last_kind = hist.last_kind.value
        learned = "yes" if hist.learned else "no"
        run_stats = book.runout.mean_stdev()
        run_band = self._band(book.runout)
        bin_lines = []
        for i, bhist in enumerate(book.bins):
            bstats = bhist.mean_stdev()
            bband = self._band(bhist)
            bin_lines.append(
                f"    {i} n={bhist.window_count}/{self.min_learn_windows}"
                f" learned={'yes' if bhist.learned else 'no'}"
                f" mean={bstats.mean:.1f}"
                f" high_bound={bband.high_bound:.1f}"
            )
        bins_block = "\n".join(bin_lines)
        gcmd.respond_info(
            "filament_force:\n"
            f"  ignore_jam_until_layer={self._layers.ignore_until} "
            f"  reported_layer={self._layers.queued_layer} "
            f"  first_layer_z={'on' if self.first_layer.enabled else 'off'}"
            f" adjustments={self.first_layer.adjustments}/{self.first_layer.max_adjustments}"
            f" total={self.first_layer.applied_mm:.3f}mm\n"
            f"  model_persistence={'on' if self.model_persistence else 'off'}"
            f" model_state={self._model_load_state}"
            f" uncertain={sum(v < 0 for v in self._restored_bins.values())}\n"
            f"  {self._model_summary()}\n"
            f"  model_save_error={self._model_save_error or '-'}\n"
            f"  {self._detection_summary()}\n"
            f"  tool={tool} last_bin={self._last_bin}"
            f" learned={learned}"
            f" windows={hist.window_count}/{self.min_learn_windows}\n"
            f"  mean={mean_g:.1f}g stdev={stdev_g:.1f}g"
            f" band=[{low_bound:.1f},{high_bound:.1f}]g"
            f" drop_ratio={self.drop_ratio:.2f}"
            f" runout_max={self.runout_max_level_g:.1f}\n"
            f"  bins:\n{bins_block}\n"
            f"  runout n={book.runout.window_count}/{self.min_learn_windows}"
            f" learned={'yes' if book.runout.learned else 'no'}"
            f" mean={run_stats.mean:.1f}"
            f" low_bound={run_band.low_bound:.1f}\n"
            f"  ref={self._force_ref:.1f}g"
            f" locked={'yes' if self._force_ref_locked else 'no'}"
            f" last_force={self._last_force:.1f}g\n"
            f"  last_level={hist.last_level:.1f}g"
            f" e_speed={self._last_e_speed:.2f}mm/s"
            f" z={last_z:.2f} kind={last_kind}\n"
            f"  suspect={'yes' if book.jam_suspect else 'no'}"
            f" anom_streak={book.jam_streak}/{self.confirm_windows}"
            f" max_gap={self.confirm_max_gap_s:.1f}s"
            f" healthy_streak={book.jam_healthy_streak}\n"
            f"  check_spike={'yes' if self._spike.active else 'no'}"
            f" last_spike={'yes' if self._spike.last_spike else 'no'}"
            f" spike_delta={self._spike.last_delta_g:.1f}g\n"
            f"  pending={self.actions.pending_recheck}"
            f" last_trip={self.last_trip.value if self.last_trip else '-'}"
            f" source={self._diag_trip_source or '-'}\n"
            f"  recovery={self._recovery.state.value}"
            f" attempts={self._recovery.attempts}"
            f" ordinary={self._recovery.ordinary_attempts}/{self.auto_resume_max_attempts}"
            f" incident={self._recovery.incident_attempts}"
            f" job_total={self._recovery_total}/{self.auto_resume_job_max_attempts}"
            f" manual={self._recovery.manual_attempts}"
            f" verified={self._recovery.healthy}"
            f" failure={self._recovery.failure or '-'}\n"
            f"  protection_fault={self._protection_fault or '-'}"
            f" sensor_age_s={self._sample_health.age(self.reactor.monotonic())}\n"
            f"  z_owned={self._z_ownership.applied_mm:.3f}mm"
            f" staged={self._z_ownership.staged_step:.3f}mm"
            f" cleanup_pending={int(self._z_ownership.cleanup_pending)}"
            f" uncertain={int(self._z_ownership.uncertain)}"
        )

    cmd_FILAMENT_FORCE_SET_TOOL_help = (
        "Bind active tool id for per-tool history: FILAMENT_FORCE_SET_TOOL TOOL=n"
    )

    def cmd_FILAMENT_FORCE_SET_TOOL(self, gcmd: GCodeCommand) -> None:
        if self._recovery.state in (RecoveryState.PREPARING, RecoveryState.RESUMING, RecoveryState.VERIFYING):
            raise gcmd.error("filament_force: tool change during recovery is unsupported")
        if self._diag.active:
            raise gcmd.error("filament_force: diagnosis still running")
        tool = gcmd.get_int("TOOL")
        self.active_tool = tool
        self._reset_stability()
        if hasattr(self, "_event_journal"):
            self._event_journal.clear_trace()
        self._window.reset()
        self._unlock_baseline()
        self._unretract_remaining = 0.0
        self._after_idle = False
        book = self._book_for(tool)
        self._ff_log(
            "set_tool",
            {
                "tool": tool,
                "bins": book.n_bins,
                "runout_learned": 1 if book.runout.learned else 0,
                "runout_windows": book.runout.window_count,
            },
        )

    cmd_FILAMENT_FORCE_RESET_help = (
        "Clear per-tool history, pending trip lockout, and re-enter learn mode: "
        "FILAMENT_FORCE_RESET [TOOL=n]"
    )

    def cmd_FILAMENT_FORCE_RESET(self, gcmd: GCodeCommand) -> None:
        if self.actions.pending_recheck or self._pause_context.owned:
            raise gcmd.error("filament_force: resolve or cancel the fault pause before resetting model")
        if self._recovery.state in (RecoveryState.PREPARING, RecoveryState.RESUMING, RecoveryState.VERIFYING):
            raise gcmd.error("filament_force: cannot reset model during recovery")
        if self._diag.active:
            raise gcmd.error("filament_force: diagnosis still running")
        self._diag_generation += 1
        self._recovery.state = RecoveryState.MONITORING
        self._recovery.clearance = False
        self._reset_stability()
        if hasattr(self, "_event_journal"):
            self._event_journal.clear_trace()
        tool = gcmd.get_int("TOOL", self.active_tool)
        book = self._book_for(tool)
        book.reset()
        tool_key = tool if tool >= 0 else -1
        self._restored_bins = {
            key: value for key, value in self._restored_bins.items()
            if key[0] != tool_key
        }
        self._model_dirty = True
        self._window.reset()
        self._spike.abort()
        self._spike.last_spike = 0
        self._spike.last_delta_g = 0.0
        self._cal.abort()
        self.actions.clear_pending()
        self.last_trip = None
        self.last_msg = ""
        self._unlock_baseline()
        self._unretract_remaining = 0.0
        self._last_bin = 0
        self._persist_reset(gcmd)
        gcmd.respond_info(
            f"filament_force: reset history for T{tool} (pending cleared)"
        )

    cmd_FILAMENT_FORCE_RESUME_help = (
        "Resume after a filament_force soft pause (runs recover_gcode then resume)"
    )

    cmd_FILAMENT_FORCE_SUPPRESS_help = (
        "Suppress scoring during probe/toolchange: "
        "FILAMENT_FORCE_SUPPRESS ENABLE=0|1 [REVALIDATE=1]"
    )

    def cmd_FILAMENT_FORCE_SUPPRESS(self, gcmd: GCodeCommand) -> None:
        if self._recovery.state in (RecoveryState.RESUMING, RecoveryState.VERIFYING):
            raise gcmd.error("filament_force: cannot suppress recovery verification")
        enable = gcmd.get_int("ENABLE", minval=0, maxval=1)
        self.suppress = bool(enable)
        self._window.reset()
        self._e_idle_since = self.reactor.monotonic()
        if not self.suppress:
            if gcmd.get_int("REVALIDATE", 0, minval=0, maxval=1):
                self._unlock_baseline()
            self._unretract_remaining = 0.0
            self._after_idle = False
        self._ff_log("suppress", {"on": 1 if self.suppress else 0})


def load_config(config: ConfigWrapper) -> FilamentForce:
    return FilamentForce(config)
