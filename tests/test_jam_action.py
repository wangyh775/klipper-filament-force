"""Regression tests for the optional learned-band jam action."""

from contextlib import nullcontext
from typing import cast
from unittest.mock import Mock, call

import pytest

from filament_force.context import LayerTimeline
from filament_force.fault_controller import install_resume_router

from filament_force.filament_force import FilamentForce, OhShitCal
from filament_force.first_layer import FirstLayerZControl
from filament_force.free_air import FreeAirDiagnostic
from filament_force.force_signal import EWindowAccumulator, TripKind
from filament_force.pause import MonitorActions, MonitorTemplate
from filament_force.pause_context import PauseContext
from filament_force.recovery import Recovery, RecoveryState
from filament_force.protection import SampleHealth
from filament_force.z_ownership import ZOwnership


@pytest.fixture
def gcode() -> Mock:
    gcode = Mock()
    gcode.get_mutex.return_value = nullcontext()
    return gcode


@pytest.fixture
def stats() -> Mock:
    stats = Mock()
    stats.get_status.return_value = {"state": "printing", "info": {"current_layer": 1}}
    return stats


@pytest.fixture
def legacy_hook() -> Mock:
    return Mock()


@pytest.fixture
def monitor(
    monkeypatch: pytest.MonkeyPatch, gcode: Mock, stats: Mock, legacy_hook: Mock
) -> FilamentForce:
    result = FilamentForce.__new__(FilamentForce)
    reactor = Mock()
    printer = Mock()
    printer.lookup_object.side_effect = lambda name, default=None: {
        "print_stats": stats,
    }.get(name, default)

    actions = MonitorActions.__new__(MonitorActions)
    actions.clear_pending()
    monkeypatch.setattr(actions, "printer", printer, raising=False)
    monkeypatch.setattr(actions, "reactor", reactor, raising=False)
    monkeypatch.setattr(actions, "gcode", gcode, raising=False)
    monkeypatch.setattr(actions, "extruder_target", lambda: 400.0)
    monkeypatch.setattr(actions, "run_template_if_set", legacy_hook)
    monkeypatch.setattr(result, "_first_layer_z_position", lambda: (0.2, True))
    monkeypatch.setattr(result, "gcode", gcode, raising=False)
    monkeypatch.setattr(result, "reactor", reactor, raising=False)
    monkeypatch.setattr(result, "printer", printer, raising=False)
    monkeypatch.setattr(result, "_spike", Mock(), raising=False)
    result.actions = actions
    result.first_layer = FirstLayerZControl()
    result.active_tool = 0
    result._triggering = result._test_runout = result.suppress = False
    result._armed = True
    result._diag_generation = 0
    result._protection_queued_at = None
    result._protection_escalated = False
    result._diagnostic_stop_queued = False
    result.diagnostic_shutdown_on_limit = True
    result._recovery = Recovery()
    result._pause_context = PauseContext()
    result._z_ownership = ZOwnership()
    result._last_e_speed = 1.5
    result._live_e_speed = 0.0
    result._live_e_at = None
    result.diagnostic_max_sample_gap_s = 0.05
    result.diagnostic_enabled = False
    result.diagnostic_auto = False
    result._window = EWindowAccumulator(detection_length=8.0, rolling_window_s=0.1)
    return result


def configure_action(monitor: FilamentForce, name: str | None = None) -> None:
    config = Mock()
    section = Mock()
    section.get_name.return_value = name
    config.get_prefix_sections.return_value = [section] if name else []
    monitor._register_jam_action(config)


def test_both_weak_actions_are_registered(
    monitor: FilamentForce, gcode: Mock
) -> None:
    configure_action(monitor)
    assert gcode.register_command.call_args_list == [
        call("FILAMENT_FORCE_JAM_ACTION", monitor._default_jam_action),
        call("FILAMENT_FORCE_CONFIRMED_JAM_ACTION", monitor._default_confirmed_jam_action),
        call("FILAMENT_FORCE_PAUSE_ACTION", monitor._default_fault_pause_action),
        call("FILAMENT_FORCE_RESUME_ACTION", monitor._default_fault_resume_action),
    ]
    monitor._default_jam_action(Mock())
    gcode.run_script_from_command.assert_not_called()


def test_custom_action_overrides_only_its_own_hook(
    monitor: FilamentForce, gcode: Mock
) -> None:
    configure_action(monitor, "gcode_macro filament_force_jam_action")
    gcode.register_command.assert_any_call(
        "FILAMENT_FORCE_CONFIRMED_JAM_ACTION", monitor._default_confirmed_jam_action
    )
    assert gcode.register_command.call_count == 3
    gcode.reset_mock()
    configure_action(monitor, "gcode_macro filament_force_confirmed_jam_action")
    gcode.register_command.assert_any_call(
        "FILAMENT_FORCE_JAM_ACTION", monitor._default_jam_action
    )
    assert gcode.register_command.call_count == 3


@pytest.mark.parametrize("source", ["band", "hard", "model_validation"])
def test_both_detectors_pause_then_invoke_preparation(
    monitor: FilamentForce, gcode: Mock, stats: Mock, legacy_hook: Mock,
    source: str,
) -> None:
    configure_action(monitor, "gcode_macro FILAMENT_FORCE_JAM_ACTION")

    def run(script: str) -> None:
        if script == "FILAMENT_FORCE_PAUSE_ACTION REASON=jam\nM400":
            stats.get_status.return_value = {"state": "paused"}

    gcode.run_script_from_command.side_effect = run
    monitor._trip(TripKind.JAM, "700g", source=source, force_g=700.0)
    assert monitor.actions.pending_recheck
    assert monitor.actions.pending_tool == 0
    assert monitor.actions.pending_target == 400.0
    assert monitor.actions.pending_reason == "jam"
    assert monitor._recovery.state is RecoveryState.WAITING_DIAGNOSIS
    hint = gcode.respond_info.call_args.args[0]
    assert "FILAMENT_FORCE_QUERY" in hint
    assert "FILAMENT_FORCE_RESUME" in hint
    assert "use RESUME" in hint
    assert "FILAMENT_FORCE_IGNORE_JAM UNTIL_LAYER=1" in hint
    assert gcode.run_script_from_command.call_args_list == [
        call("FILAMENT_FORCE_PAUSE_ACTION REASON=jam\nM400"),
        call("FILAMENT_FORCE_JAM_ACTION TOOL=0 FORCE_G=700.000 TARGET=400.00 FIRST_LAYER=1"
             f" SOURCE={source} E_SPEED={0.0 if source == 'hard' else 1.5:.3f}"),
        call("M400"),
    ]
    assert legacy_hook.call_args.args[0] is MonitorTemplate.JAM
    assert not monitor._recovery.clearance
    assert not monitor._triggering


def test_failing_custom_action_keeps_pause(
    monitor: FilamentForce, gcode: Mock, stats: Mock
) -> None:
    configure_action(monitor, "gcode_macro FILAMENT_FORCE_JAM_ACTION")

    def run(script: str) -> None:
        if script.startswith("FILAMENT_FORCE_JAM_ACTION"):
            raise RuntimeError("macro failed")
        stats.get_status.return_value = {"state": "paused"}

    gcode.run_script_from_command.side_effect = run
    monitor._trip(TripKind.JAM, "700g", source="band", force_g=700.0)
    assert monitor._recovery.state is RecoveryState.FAILED
    assert monitor.actions.pending_recheck
    assert stats.get_status.return_value["state"] == "paused"


def test_runout_retains_independent_pause(
    monitor: FilamentForce, gcode: Mock
) -> None:
    configure_action(monitor, "gcode_macro FILAMENT_FORCE_JAM_ACTION")
    monitor._trip(TripKind.RUNOUT, "fault", source="band")
    assert gcode.run_script_from_command.call_args_list == [
        call("FILAMENT_FORCE_PAUSE_ACTION REASON=runout\nM400"),
    ]
    assert monitor.actions.pending_recheck


def test_no_pause_ack_blocks_preparation(
    monitor: FilamentForce, gcode: Mock
) -> None:
    configure_action(monitor)
    monitor._trip(TripKind.JAM, "fault", source="band")
    assert monitor._recovery.state is RecoveryState.FAILED
    assert gcode.run_script_from_command.call_args_list == [call("FILAMENT_FORCE_PAUSE_ACTION REASON=jam\nM400")]
    cast(Mock, monitor.printer).invoke_shutdown.assert_called_once()


def test_pause_exception_escalates_to_shutdown(monitor: FilamentForce, gcode: Mock) -> None:
    gcode.run_script_from_command.side_effect = RuntimeError("pause failed")
    monitor._trip(TripKind.JAM, "fault", source="hard")
    cast(Mock, monitor.printer).invoke_shutdown.assert_called_once()
    assert monitor._recovery.state is RecoveryState.FAILED


def test_watchdog_stops_print_when_stream_is_stale(
    monitor: FilamentForce, gcode: Mock, stats: Mock,
) -> None:
    monitor.enabled = True
    monitor._sample_health = SampleHealth()
    monitor.sensor_timeout_s = 2.0
    monitor._watchdog_started = 0.0
    monitor._protection_queued = False
    monitor._force_ref_locked = False
    monitor._armed = False
    monitor._protection_watchdog(-30.)
    monitor._protection_watchdog(0.)
    cast(Mock, monitor.reactor).register_callback.assert_not_called()
    assert monitor._watchdog_started is None
    monitor._force_ref_locked = True
    monitor._armed = True
    monitor._watchdog_started = 0.
    monitor._diag = FreeAirDiagnostic()
    monitor._cal = OhShitCal()
    monitor._spike.active = False
    reactor = cast(Mock, monitor.reactor)
    monitor._protection_watchdog(1.9)
    reactor.register_callback.assert_not_called()
    monitor._protection_watchdog(2.0)
    callback = reactor.register_callback.call_args.args[0]
    monitor._protection_watchdog(2.25)
    reactor.register_callback.assert_called_once()

    # The simulated G-code script contains an actual newline.
    gcode.run_script_from_command.side_effect = lambda _script: stats.get_status.configure_mock(
        return_value={"state": "paused"}
    )
    callback(2.25)
    assert monitor.actions.pending_reason == "protection"
    assert monitor._recovery.state is RecoveryState.FAILED
    assert monitor._protection_fault == "load cell stream stale"
    assert not monitor._protection_queued
    cast(Mock, monitor.printer).invoke_shutdown.assert_not_called()


def test_stale_watchdog_callback_cannot_pause_new_job(
    monitor: FilamentForce, gcode: Mock,
) -> None:
    monitor.enabled = True
    monitor._protection_queued = True
    monitor._diag_generation = 2
    monitor._stop_unprotected(1, "load cell stream stale")
    assert not monitor._protection_queued
    gcode.run_script_from_command.assert_not_called()


def test_z_cleanup_checks_observed_origin(
    monitor: FilamentForce, gcode: Mock, stats: Mock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    stats.get_status.return_value = {"state": "complete"}
    owned = monitor._z_ownership
    owned.stage(.1, .12, .02)
    owned.commit(.12)
    owned.finish_job()
    origin = Mock(side_effect=[.12, .1])
    monkeypatch.setattr(monitor, "_current_z_origin", origin)
    monitor._undo_recovery_z(monitor._diag_generation)
    gcode.run_script_from_command.assert_called_once_with("SET_GCODE_OFFSET Z_ADJUST=-0.020000 MOVE=0")
    assert not owned.cleanup_pending and owned.applied_mm == 0


def test_z_cleanup_refuses_new_print_without_losing_record(
    monitor: FilamentForce, gcode: Mock,
) -> None:
    owned = monitor._z_ownership
    owned.stage(.1, .12, .02)
    owned.commit(.12)
    owned.finish_job()
    monitor._undo_recovery_z(monitor._diag_generation)
    gcode.run_script_from_command.assert_not_called()
    assert owned.cleanup_pending and owned.uncertain and owned.applied_mm == .02


def test_z_cleanup_callback_does_not_touch_new_generation(
    monitor: FilamentForce, gcode: Mock,
) -> None:
    owned = monitor._z_ownership
    owned.stage(.1, .12, .02)
    owned.commit(.12)
    owned.finish_job()
    monitor._undo_recovery_z(monitor._diag_generation - 1)
    gcode.run_script_from_command.assert_not_called()
    assert owned.cleanup_pending and not owned.uncertain


def test_manual_recovery_preparation_failure_keeps_pending_reason(
    monitor: FilamentForce, gcode: Mock, stats: Mock, legacy_hook: Mock,
) -> None:
    stats.get_status.return_value = {"state": "paused"}
    monitor._diag = FreeAirDiagnostic()
    monitor.actions.set_pending(tool=0, target=400, reason="jam")
    monitor._pause_context.request("jam", None)
    monitor._pause_context.acknowledge()
    monitor._recovery.fail("jam")
    monitor._recovery.record_auto_attempt(first=False)
    legacy_hook.side_effect = RuntimeError("recover macro failed")
    command = Mock()
    command.get.return_value = None
    command.error.side_effect = lambda message: RuntimeError(message)
    with pytest.raises(RuntimeError, match="manual recovery failed"):
        monitor.cmd_FILAMENT_FORCE_RESUME(command)
    assert monitor.actions.pending_recheck and monitor.actions.pending_reason == "jam"
    assert monitor._recovery.state is RecoveryState.FAILED
    assert monitor._recovery.manual_attempts == 1
    assert monitor._recovery.attempts == 1
    gcode.run_script_from_command.assert_not_called()


def test_failure_transition_publishes_once(monitor: FilamentForce, monkeypatch: pytest.MonkeyPatch) -> None:
    publish = Mock()
    monkeypatch.setattr(monitor, "_publish_event", publish)
    monitor._recovery.prepare()
    monitor._fail_recovery("timeout")
    monitor._fail_recovery("timeout")
    publish.assert_called_once_with("recovery_failed", reason="timeout", previous_state="preparing")
    monitor._recovery.prepare()
    monitor._fail_recovery("timeout")
    assert publish.call_count == 2


def test_watchdog_sensor_event_links_failure(monitor: FilamentForce, gcode: Mock,
                                             stats: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    from filament_force.events import EventJournal

    monitor.enabled = True
    monitor.event_enabled = True
    monitor.sensor_name = "load_cell_probe"
    monitor._sample_health = SampleHealth()
    monitor._event_journal = EventJournal()
    monitor._incident_id = None
    monitor._incident_filename = ""
    monitor._force_ref_locked = False
    monitor._protection_queued = True
    cast(Mock, monitor.reactor).monotonic.return_value = 3.0
    gcode.run_script_from_command.side_effect = lambda _script: stats.get_status.configure_mock(
        return_value={"state": "paused"}
    )
    monitor._stop_unprotected(monitor._diag_generation, "load cell stream stale")
    events = monitor._event_journal.status()
    assert [e["kind"] for e in events] == ["sensor_fault", "recovery_failed", "pause"]
    assert events[0]["window"]["samples"] == []
    assert events[1]["incident_id"] == events[0]["event_id"]
    assert monitor.actions.pending_reason == "protection"


def test_d_fault_z_cleanup_command_exception_retains_ownership(
    monitor: FilamentForce, gcode: Mock, stats: Mock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    stats.get_status.return_value = {"state": "complete"}
    owned = monitor._z_ownership
    owned.stage(.1, .12, .02)
    owned.commit(.12)
    owned.finish_job()
    monkeypatch.setattr(monitor, "_current_z_origin", lambda: .12)
    gcode.run_script_from_command.side_effect = RuntimeError("injected offset failure")
    monitor._undo_recovery_z(monitor._diag_generation)
    assert owned.applied_mm == .02 and owned.cleanup_pending and owned.uncertain


def test_d_fault_observer_exception_does_not_prevent_fault_pause(
    monitor: FilamentForce, gcode: Mock, stats: Mock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from filament_force.events import EventJournal

    monitor.event_enabled = True
    monitor._event_journal = EventJournal()
    monitor._incident_id = None
    monitor._incident_filename = ""
    cast(Mock, monitor.reactor).monotonic.return_value = 3.0
    cast(Mock, monitor.printer).send_event.side_effect = RuntimeError("listener crash")
    monitor._publish_event("recovery_failed", reason="injected")
    callback = cast(Mock, monitor.reactor).register_callback.call_args.args[0]
    callback(3.0)
    gcode.run_script_from_command.side_effect = lambda _script: stats.get_status.configure_mock(
        return_value={"state": "paused"}
    )
    assert monitor._ensure_fault_pause("injected")
    assert monitor._event_journal.status()[0]["reason"] == "injected"


def test_d_fault_resume_macro_continues_print_after_sensor_stops(monitor: FilamentForce) -> None:
    monitor.enabled = True
    monitor._sample_health = SampleHealth(last_mcu=1.0, last_host=0.0)
    monitor.sensor_timeout_s = 2.0
    monitor._watchdog_started = 0.0
    monitor._protection_queued = False
    monitor._force_ref_locked = True
    monitor._diag = FreeAirDiagnostic()
    monitor._cal = OhShitCal()
    monitor._spike.active = False
    monitor._recovery.state = RecoveryState.RESUMING
    monitor._protection_watchdog(3.0)
    assert cast(Mock, monitor.reactor).register_callback.called


def test_d_fault_native_listener_cannot_mutate_retained_event(
    monitor: FilamentForce,
) -> None:
    from filament_force.events import EventJournal

    monitor.event_enabled = True
    monitor._event_journal = EventJournal()
    monitor._incident_id = None
    monitor._incident_filename = ""
    cast(Mock, monitor.reactor).monotonic.return_value = 3.0

    def mutate(_name: str, payload: dict[str, object]) -> None:
        payload["kind"] = "corrupted"

    cast(Mock, monitor.printer).send_event.side_effect = mutate
    monitor._publish_event("recovery_failed", reason="injected")
    cast(Mock, monitor.reactor).register_callback.call_args.args[0](3.0)
    assert monitor._event_journal.status()[0]["kind"] == "recovery_failed"


def test_protection_escalates_if_pause_callback_cannot_acquire_mutex(monitor: FilamentForce) -> None:
    monitor.enabled = True
    monitor._sample_health = SampleHealth(last_mcu=1.0, last_host=0.0)
    monitor.sensor_timeout_s = 2.0
    monitor._watchdog_started = 0.0
    monitor._protection_queued = False
    monitor._force_ref_locked = True
    monitor._recovery.state = RecoveryState.RESUMING
    monitor._protection_watchdog(3.0)
    monitor.protection_pause_timeout_s = 2.5
    monitor._protection_watchdog(5.1)
    cast(Mock, monitor.printer).invoke_shutdown.assert_not_called()
    monitor._protection_watchdog(5.5)
    monitor._protection_watchdog(6.0)
    cast(Mock, monitor.printer).invoke_shutdown.assert_called_once_with(
        "filament_force: protection pause deadline exceeded (load cell stream stale)")


def test_diagnostic_shutdown_is_latched_and_mutex_free(monitor: FilamentForce) -> None:
    d = FreeAirDiagnostic(limit_hit=True)
    monitor._queue_diagnostic_shutdown(d)
    monitor._queue_diagnostic_shutdown(d)
    reactor = cast(Mock, monitor.reactor)
    reactor.register_callback.assert_called_once()
    reactor.register_callback.call_args.args[0](1.0)
    cast(Mock, monitor.printer).invoke_shutdown.assert_called_once()


def test_custom_fault_macros_registered_independently(monitor: FilamentForce, gcode: Mock) -> None:
    configure_action(monitor, "gcode_macro FILAMENT_FORCE_PAUSE_ACTION")
    commands = [c.args[0] for c in gcode.register_command.call_args_list]
    assert "FILAMENT_FORCE_PAUSE_ACTION" not in commands
    assert "FILAMENT_FORCE_RESUME_ACTION" in commands
    gcode.reset_mock()
    configure_action(monitor, "gcode_macro FILAMENT_FORCE_RESUME_ACTION")
    commands = [c.args[0] for c in gcode.register_command.call_args_list]
    assert "FILAMENT_FORCE_RESUME_ACTION" not in commands
    assert "FILAMENT_FORCE_PAUSE_ACTION" in commands
    assert monitor._custom_resume_action


def test_ordinary_pause_not_claimed(monitor: FilamentForce, gcode: Mock, stats: Mock) -> None:
    stats.get_status.return_value = {"state": "paused"}
    assert monitor._ensure_fault_pause("jam")
    assert not monitor._pause_context.owned
    gcode.run_script_from_command.assert_not_called()


def test_owned_pause_resume_share_identifier(monitor: FilamentForce, gcode: Mock,
                                             stats: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    publish = Mock()
    monkeypatch.setattr(monitor, "_publish_event", publish)
    monitor.actions.set_pending(reason="jam")
    monitor._incident_id = "incident"
    gcode.run_script_from_command.side_effect = lambda _s: stats.get_status.configure_mock(
        return_value={"state": "paused"})
    assert monitor._ensure_fault_pause("jam")
    assert monitor._ensure_fault_pause("jam")
    assert publish.call_count == 1
    pause_id = monitor._pause_context.pause_id
    gcode.run_script_from_command.side_effect = lambda _s: stats.get_status.configure_mock(
        return_value={"state": "printing"})
    monitor._execute_fault_resume("30", "manual")
    monitor._acknowledge_fault_resume("manual")
    assert publish.call_args.args == ("resume",)
    assert publish.call_args.kwargs["pause_id"] == pause_id
    assert publish.call_args.kwargs["pause_incident_id"] == "incident"
    assert publish.call_args.kwargs["resume_mode"] == "manual"
    assert not monitor._pause_context.owned
    gcode.run_script_from_command.assert_called_with(
        "FILAMENT_FORCE_RESUME_ACTION MODE=manual REASON=jam VELOCITY=30")


def test_fault_resume_without_pending_does_not_resume_normal_pause(
    monitor: FilamentForce, gcode: Mock, stats: Mock,
) -> None:
    stats.get_status.return_value = {"state": "paused"}
    monitor._diag = FreeAirDiagnostic()
    command = Mock()
    command.get.return_value = None
    monitor.cmd_FILAMENT_FORCE_RESUME(command)
    gcode.run_script_from_command.assert_not_called()


def test_weak_defaults_reuse_native_commands(monitor: FilamentForce, gcode: Mock) -> None:
    monitor.actions.has_template = {}
    monitor._default_fault_pause_action(Mock())
    command = Mock()
    command.get.return_value = "25"
    monitor._default_fault_resume_action(command)
    assert gcode.run_script_from_command.call_args_list == [call("PAUSE"), call("RESUME VELOCITY=25")]


def test_resume_ack_waits_for_virtual_sd_status(monitor: FilamentForce, stats: Mock,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    stats.get_status.return_value = {"state": "paused"}
    reactor = cast(Mock, monitor.reactor)
    reactor.monotonic.return_value = 1.0
    monkeypatch.setattr(monitor, "_jam_action_paused", lambda: False)
    reactor.pause.side_effect = lambda _t: stats.get_status.configure_mock(
        return_value={"state": "printing"})
    assert monitor._wait_fault_resume_ack(monitor._diag_generation)
    reactor.pause.assert_called_once()


def test_resume_ack_timeout_does_not_emit_resume(monitor: FilamentForce, stats: Mock,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    stats.get_status.return_value = {"state": "paused"}
    reactor = cast(Mock, monitor.reactor)
    reactor.monotonic.side_effect = [1.0, 3.0]
    # print_stats queries the same reactor, so use fixed test state here.
    monkeypatch.setattr(monitor.actions, "is_printing", lambda: False)
    monkeypatch.setattr(monitor.actions, "in_print_job", lambda: True)
    monkeypatch.setattr(monitor, "_jam_action_paused", lambda: True)
    assert not monitor._wait_fault_resume_ack(monitor._diag_generation)
    reactor.register_callback.assert_not_called()


def test_explicit_fault_pause_does_not_fabricate_jam(monitor: FilamentForce, gcode: Mock,
                                                     stats: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    publish = Mock()
    monkeypatch.setattr(monitor, "_publish_event", publish)
    gcode.run_script_from_command.side_effect = lambda _s: stats.get_status.configure_mock(
        return_value={"state": "paused"})
    monitor.cmd_FILAMENT_FORCE_PAUSE(Mock())
    assert monitor.actions.pending_reason == "manual"
    assert monitor._recovery.state is RecoveryState.WAITING_RECOVERY
    assert monitor._pause_context.owned
    assert publish.call_args.args == ("pause",)
    assert publish.call_count == 1


def test_g_old_protection_callback_does_not_clear_new_ticket(monitor: FilamentForce, gcode: Mock) -> None:
    from filament_force.protection_controller import queue_protection, clear_protection_queue

    monitor.enabled = True
    monitor._protection_queued = False
    monitor._diag_generation = 1
    reactor = cast(Mock, monitor.reactor)
    assert queue_protection(monitor, 1., "load cell stream stale")
    old = reactor.register_callback.call_args.args[0]
    clear_protection_queue(monitor)
    monitor._diag_generation = 2
    assert queue_protection(monitor, 2., "force baseline unavailable")
    old(2.1)
    assert monitor._protection_queued
    assert monitor._protection_generation == 2
    assert monitor._protection_queued_at == 2.
    gcode.run_script_from_command.assert_not_called()


def test_h_hard_force_dwell_does_not_span_sample_gap(
    monitor: FilamentForce, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise actual sensor callback, not just the pure dwell helper."""
    reactor = cast(Mock, monitor.reactor)
    monitor._estimated_print_time = lambda now: now
    monitor.sample_max_age_s = 1.
    monitor.window_max_sample_gap_s = .05
    monitor._sample_health = SampleHealth()
    monitor._resume_capture = None
    monitor._diag = FreeAirDiagnostic()
    monitor._cal = OhShitCal()
    monitor._spike.active = False
    monitor._last_force_sample_time = None
    monitor._jam_above_since = None
    monitor._force_ref_locked = True
    monitor._force_ref = 1000.
    monitor._seen_forward_e = True
    monitor._unretract_remaining = 0.
    monitor._e_idle_since = None
    monitor._last_bin = 0
    monitor.oh_shit_force = 4000.
    monitor.jam_dwell_s = .15
    monkeypatch.setattr(monitor, "_trip", Mock())
    for timestamp in (1., 1.04, 1.08, 1.30, 1.34, 1.38):
        reactor.monotonic.return_value = timestamp
        assert monitor._force_client({"data": [[timestamp, 5500.]]})
    reactor.register_callback.assert_not_called()
    for timestamp in (1.42, 1.46):
        reactor.monotonic.return_value = timestamp
        monitor._force_client({"data": [[timestamp, 5500.]]})
    reactor.register_callback.assert_called_once()
    callback = reactor.register_callback.call_args.args[0]
    callback(1.46)
    assert cast(Mock, monitor._trip).call_args.kwargs["source"] == "hard"


def test_h_late_diagnostic_shutdown_does_not_stop_new_job(
    monitor: FilamentForce,
) -> None:
    monitor._queue_diagnostic_shutdown(FreeAirDiagnostic(limit_hit=True))
    callback = cast(Mock, monitor.reactor).register_callback.call_args.args[0]
    monitor._diag_generation += 1
    callback(2.)
    cast(Mock, monitor.printer).invoke_shutdown.assert_not_called()
    assert not monitor._diagnostic_stop_queued


def test_h_event_journal_failure_never_blocks_local_jam(
    monitor: FilamentForce, gcode: Mock, stats: Mock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from filament_force.events import EventJournal
    monitor.event_enabled = True
    monitor._incident_id = None
    monitor._incident_filename = ""
    monitor._event_journal = EventJournal()
    monitor._force_ref_locked = False
    monitor.detection_length = 8.
    monitor.oh_shit_force = 4000.
    cast(Mock, monitor.reactor).monotonic.return_value = 10.
    monkeypatch.setattr(monitor._event_journal, "emit", Mock(side_effect=RuntimeError("journal failure")))
    def run(script: str) -> None:
        if script.startswith("FILAMENT_FORCE_PAUSE_ACTION"):
            stats.get_status.return_value = {"state": "paused"}
    gcode.run_script_from_command.side_effect = run
    monitor._trip(TripKind.JAM, "1000g", source="band", force_g=1000.)
    assert monitor.actions.pending_reason == "jam"
    assert monitor._pause_context.owned
    assert monitor._recovery.state is RecoveryState.WAITING_DIAGNOSIS
    assert monitor._incident_id is None


def test_h_old_diagnostic_stop_cannot_suppress_new_generation_limit(
    monitor: FilamentForce,
) -> None:
    reactor = cast(Mock, monitor.reactor)
    monitor._diag_generation = 1
    monitor._queue_diagnostic_shutdown(FreeAirDiagnostic(limit_hit=True))
    old = reactor.register_callback.call_args.args[0]
    monitor._diag_generation = 2
    monitor._queue_diagnostic_shutdown(FreeAirDiagnostic(limit_hit=True))
    assert reactor.register_callback.call_count == 2
    new = reactor.register_callback.call_args.args[0]
    old(2.)
    assert monitor._diagnostic_stop_queued
    assert monitor._diagnostic_stop_generation == 2
    cast(Mock, monitor.printer).invoke_shutdown.assert_not_called()
    new(2.1)
    cast(Mock, monitor.printer).invoke_shutdown.assert_called_once()
    assert not monitor._diagnostic_stop_queued


def test_continuous_diagnosis_without_qualified_distance_submits_no_motion(
    monitor: FilamentForce, gcode: Mock, stats: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    stats.get_status.return_value = {"state": "paused"}
    monitor.actions.set_pending(tool=0, target=400., reason="jam")
    monitor.diagnostic_enabled = True
    monitor._diag = FreeAirDiagnostic(reference=300.)
    monitor._diag_attempted = False
    monitor._diag_trip_source = "hard"
    monitor._force_ref = 300.
    monitor._force_ref_locked = True
    monitor.oh_shit_force = 4000.
    monitor.diagnostic_max_extrusion = 0.
    monitor.diagnostic_speed = 3.
    monitor.diagnostic_match_speed = False
    monitor._incident_speed = 3.
    monitor.diagnostic_timeout = 60.
    monitor.detection_length = 7.
    monitor.confirm_windows = 3
    monitor.diagnostic_healthy_windows = 3
    monitor._spike.active = False
    monkeypatch.setattr(monitor, "_cal", Mock(active=False), raising=False)
    monkeypatch.setattr(monitor, "_load_cell", Mock(), raising=False)
    monkeypatch.setattr(monitor, "_estimated_print_time", lambda t: t, raising=False)
    monkeypatch.setattr(monitor, "_diagnostic_ready", lambda _g: True)
    event = Mock()
    monkeypatch.setattr(monitor, "_publish_event", event)
    gcmd = Mock()
    gcmd.get_int.side_effect = lambda name, default=0, **kwargs: (
        1 if name == "CLEARANCE" else default)
    gcmd.error.side_effect = lambda message: RuntimeError(message)
    with pytest.raises(RuntimeError, match="extrusion_distance.*finite and positive"):
        monitor.cmd_FILAMENT_FORCE_DIAGNOSE(gcmd)
    gcode.run_script_from_command.assert_not_called()
    cast(Mock, monitor.printer).invoke_shutdown.assert_not_called()
    assert monitor.actions.pending_recheck
    assert monitor._recovery.state is RecoveryState.FAILED
    event.assert_any_call("diagnosis_result", result="inconclusive",
                          reason="diagnostic_distance_unqualified")


def test_resume_router_without_existing_command(monitor: FilamentForce, gcode: Mock) -> None:
    gcode.register_command.return_value = None
    install_resume_router(monitor)
    gcode.register_command.assert_called_once_with("RESUME", None)


def test_resume_router_preserves_user_macro(monitor: FilamentForce, gcode: Mock) -> None:
    original = Mock()
    gcode.register_command.return_value = original
    install_resume_router(monitor)
    name, resume = gcode.register_command.call_args.args
    assert name == "RESUME"
    command = Mock()
    resume(command)
    original.assert_called_once_with(command)


@pytest.mark.parametrize("reason", ["jam", "runout", "protection"])
def test_resume_router_rejects_stale_samples(
    monitor: FilamentForce, gcode: Mock, stats: Mock, reason: str,
) -> None:
    original = Mock()
    gcode.register_command.return_value = original
    install_resume_router(monitor)
    resume = gcode.register_command.call_args.args[1]
    stats.get_status.return_value = {"state": "paused"}
    monitor.actions.set_pending(tool=0, target=400., reason=reason)
    monitor._pause_context.request(reason, None)
    monitor._pause_context.acknowledge()
    monitor._diag = FreeAirDiagnostic()
    monitor.tare_reference_g = monitor._force_ref = 0.
    monitor._force_ref_locked = True
    monitor._sample_health = SampleHealth(last_host=1.)
    monitor.sensor_timeout_s = 1.
    cast(Mock, monitor.reactor).monotonic.return_value = 10.
    command = Mock()
    command.error.side_effect = lambda message: RuntimeError(message)
    with pytest.raises(RuntimeError, match="fresh sensor"):
        resume(command)
    assert monitor.actions.pending_recheck and monitor._pause_context.owned
    original.assert_not_called()
    gcode.run_script_from_command.assert_not_called()


def test_manual_resume_available_after_auto_verification_timeout(
    monitor: FilamentForce, gcode: Mock, stats: Mock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    stats.get_status.return_value = {"state": "paused"}
    monitor.actions.set_pending(tool=0, target=400., reason="jam")
    monitor._pause_context.request("jam", None)
    monitor._pause_context.acknowledge()
    monitor._diag = FreeAirDiagnostic()
    monitor._force_ref = -2000.
    monitor._force_ref_locked = True
    monitor.tare_reference_g = -2000.
    monitor.last_msg = "jam"
    monitor._sample_health = SampleHealth(last_host=10.)
    monitor.sensor_timeout_s = 1.
    monitor._restored_bins = {}
    cast(Mock, monitor.reactor).monotonic.return_value = 10.
    monkeypatch.setattr(monitor, "_book_for", Mock())
    monkeypatch.setattr(monitor, "_arm", Mock())
    original = Mock()
    gcode.register_command.return_value = original
    install_resume_router(monitor)
    resume = gcode.register_command.call_args.args[1]
    monitor.actions.has_template = {}

    def dispatch(script: str) -> None:
        inner = Mock()
        inner.get.return_value = "30"
        if script == "FILAMENT_FORCE_RESUME_ACTION MODE=manual REASON=jam VELOCITY=30":
            monitor._default_fault_resume_action(inner)
        else:
            assert script == "RESUME VELOCITY=30"
            resume(inner)

    gcode.run_script_from_command.side_effect = dispatch
    monkeypatch.setattr(monitor, "_wait_fault_resume_ack", Mock(return_value=True))
    monkeypatch.setattr(monitor, "_acknowledge_fault_resume", Mock())

    monitor._pause_recovery("verification timeout", 0, 400.)
    assert monitor._force_ref_locked
    assert monitor._force_ref == -2000.
    gcmd = Mock()
    gcmd.get.return_value = "30"
    gcmd.error.side_effect = RuntimeError
    resume(gcmd)
    original.assert_called_once()
    assert not monitor.actions.pending_recheck
    assert monitor._recovery.state is RecoveryState.MONITORING


@pytest.mark.parametrize("tail_force,should_resume", [(1300., True), (2300., False)])
def test_diagnostic_command_uses_final_tail_before_recovery(
    monitor: FilamentForce, gcode: Mock, stats: Mock, monkeypatch: pytest.MonkeyPatch,
    tail_force: float, should_resume: bool,
) -> None:
    from filament_force.detection_pipeline import ToolForceBook
    from filament_force.events import EventJournal
    from filament_force.signal_core import Sample

    stats.get_status.return_value = {"state": "paused"}
    monitor.actions.set_pending(tool=0, target=400., reason="jam")
    monitor._diag = FreeAirDiagnostic(reference=300.)
    monitor._diag_attempted = monitor._diag_first_layer = False
    monitor._diag_trip_source = "hard"
    monitor.diagnostic_enabled = True
    monitor.diagnostic_match_speed = False
    monitor.diagnostic_speed = monitor._incident_speed = 2.
    monitor.diagnostic_max_extrusion = 24.
    monitor.diagnostic_timeout = 60.
    monitor.diagnostic_healthy_windows = 3
    monitor.oh_shit_force = 4000.
    monitor.jam_dwell_s = .15
    monitor._force_ref_locked = True
    monitor._force_ref = 300.
    monitor.speed_bin_edges = (1.,)
    monitor._restored_bins = {}
    monitor.high_sigma = 4.
    monitor.min_delta_g = 15.
    monitor.confirm_windows = 3
    monitor.recover_windows = 2
    monitor.drop_ratio = .35
    monitor.runout_max_level_g = 80.
    monitor.sigma_jam = True
    monitor.confirm_max_gap_s = 30.
    monitor.detection_length = 7.
    monitor.rolling_window = .05
    monitor.window_min_samples = 5
    monitor.window_max_sample_gap_s = .05
    monitor.poll_interval = .25
    monitor.sample_max_age_s = 1.
    monitor.sensor_timeout_s = 2.
    monitor._event_journal = EventJournal()
    monitor._client_attached = True
    monitor._spike.active = False
    monitor._cal = OhShitCal()
    monkeypatch.setattr(monitor, "_load_cell", Mock(), raising=False)
    monkeypatch.setattr(monitor, "_extruder", Mock(), raising=False)
    monkeypatch.setattr(monitor, "_estimated_print_time", lambda t: t, raising=False)
    monkeypatch.setattr(monitor, "_sample_health", Mock(age=lambda _t: .01), raising=False)
    monkeypatch.setattr(monitor, "_diagnostic_ready", lambda _generation: True)

    book = ToolForceBook(2, 16, 5)
    for _ in range(5):
        book.bins[1].append(1000.)
        book.runout.append(1000.)
    monkeypatch.setattr(monitor, "_book_for", lambda _tool: book)
    toolhead = Mock()
    toolhead.check_busy.side_effect = [(0., 1., True), (13., 14., True)]
    toolhead.get_position.return_value = [0., 0., 1., 0.]
    toolhead.get_extruder.return_value = monitor._extruder
    cast(Mock, monitor.printer).lookup_object.side_effect = lambda name, default=None: {
        "toolhead": toolhead, "print_stats": stats,
    }.get(name, default)
    position = 0.
    reactor = cast(Mock, monitor.reactor)
    reactor.monotonic.return_value = 1.
    monkeypatch.setattr(monitor, "_extruder_pos", lambda _t: position)

    def submit(script: str) -> None:
        nonlocal position
        if script.startswith("G1 E"):
            evidence = monitor._continuous_diag
            assert evidence is not None
            for i in range(1201):
                position = i / 50.
                load = 1300. if position <= 21. else tail_force
                evidence.note(Sample(1. + i / 100., load), position)
            reactor.monotonic.return_value = 14.

    gcode.run_script_from_command.side_effect = submit
    publish, resume = Mock(), Mock()
    monkeypatch.setattr(monitor, "_publish_event", publish)
    monkeypatch.setattr(monitor, "_resume_after_diagnosis", resume)
    gcmd = Mock()
    gcmd.get_int.side_effect = lambda name, default=0, **kwargs: (
        1 if name in ("CLEARANCE", "RECOVER") else default)
    gcmd.error.side_effect = lambda detail: RuntimeError(detail)
    monitor.cmd_FILAMENT_FORCE_DIAGNOSE(gcmd)
    expected = "flow_compatible" if should_resume else "inconclusive"
    event = next(call for call in publish.call_args_list if call.args == ("diagnosis_result",))
    assert event.kwargs["result"] == expected
    assert event.kwargs["reference_compatible"] is should_resume
    assert resume.called is should_resume
    assert monitor._continuous_diag is None

@pytest.mark.parametrize("end", [0, 1, 3])
def test_ignore_early_jam(monitor: FilamentForce, stats: Mock, gcode: Mock, end: int) -> None:
    monitor._layers = layers = LayerTimeline()
    layers.mark(1, lambda cb: cb(1.))
    monitor._protection_queued = False
    monitor._protection_fault = ""
    cmd = Mock()
    cmd.error.side_effect = ValueError
    cmd.get_int.return_value = 3
    with pytest.raises(ValueError):
        monitor.cmd_FILAMENT_FORCE_IGNORE_JAM(cmd)
    configure_action(monitor)
    gcode.run_script_from_command.side_effect = lambda _: stats.get_status.configure_mock(
        return_value={"state": "paused"})
    monitor._trip(TripKind.JAM, "4100g", source="hard", force_g=4100.)
    gcode.run_script_from_command.reset_mock()
    for reason in ("protection", "runout"):
        monitor.actions.pending_reason = reason
        with pytest.raises(ValueError):
            monitor.cmd_FILAMENT_FORCE_IGNORE_JAM(cmd)
    monitor.actions.pending_reason = "jam"
    monitor._incident_layer = None
    with pytest.raises(ValueError):
        monitor.cmd_FILAMENT_FORCE_IGNORE_JAM(cmd)
    monitor._incident_layer = 1
    monitor.cmd_FILAMENT_FORCE_IGNORE_JAM(cmd)
    cmd.get_int.assert_called_with("UNTIL_LAYER", minval=0, maxval=3)
    assert monitor.actions.pending_recheck and monitor._pause_context.owned
    gcode.run_script_from_command.assert_not_called()
    assert layers.ignore_jam(1, 0) and not layers.ignore_jam(1, 1)
    assert not layers.ignore_jam(None, 0)
    cmd.get_int.return_value = end
    monitor.cmd_FILAMENT_FORCE_IGNORE_JAM(cmd)
    assert layers.ignore_jam(1, 0) == bool(end)
    layers.mark(2, lambda cb: cb(2.))
    assert layers.ignore_jam(2, 0) == (end == 3)
    layers.mark(4, lambda cb: cb(4.))
    assert not layers.ignore_sample(4., 0)
    assert layers.ignore_until == 0
    layers.ignore_until = 3
    layers.clear()
    assert layers.ignore_until == 0


@pytest.mark.parametrize("end", [1, 3])
def test_ignore_jam_skips_overload_until_executed_boundary(monitor: FilamentForce, end: int) -> None:
    from filament_force.protection_controller import observe_hard_force
    from filament_force.signal_core import Sample

    monitor._layers = layers = LayerTimeline()
    layers.mark(1, lambda cb: cb(1.))
    layers.ignore_until, layers.ignore_tool = end, 0
    layers.mark(end + 1, lambda cb: cb(1.48))
    monitor._force_ref_locked = monitor._seen_forward_e = True
    monitor._force_ref = 0.
    monitor._spike.active = False
    monitor._jam_above_since = None
    monitor._last_bin = 0
    monitor.oh_shit_force = 4000.
    monitor.jam_dwell_s = .15
    monitor.window_max_sample_gap_s = .05
    callback = cast(Mock, monitor.reactor).register_callback
    for i in range(8):
        observe_hard_force(monitor, Sample(1. + i * .04, 4200.))
    callback.assert_not_called()
    for t in (1.32, 1.36, 1.40, 1.44):
        observe_hard_force(monitor, Sample(t, 4200.))
    assert monitor._jam_above_since is None
    assert layers.ignore_until == end
    for t in (1.48, 1.52, 1.56, 1.60):
        observe_hard_force(monitor, Sample(t, 4200.))
    assert layers.ignore_until == 0
    callback.assert_not_called()
    observe_hard_force(monitor, Sample(1.64, 4200.))
    callback.assert_called_once()
