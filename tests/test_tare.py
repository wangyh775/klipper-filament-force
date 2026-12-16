from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest

from filament_force.filament_force import FilamentForce
from filament_force.free_air import FreeAirDiagnostic
from filament_force.pause_context import PauseContext
from filament_force.protection import SampleHealth
from filament_force.recovery import Recovery
from filament_force.signal_core import EWindowAccumulator
from filament_force.tare_controller import PrintExtrusionGuard
from filament_force.signal_core import Sample
from filament_force.tare import TareCapture


def capture(values: list[float]) -> TareCapture:
    result = TareCapture(1., 1.2, 100., .05)
    for i, value in enumerate(values):
        result.note(Sample(1. + .04 * i, value))
    return result


def test_tare_signed_mean_and_coverage() -> None:
    assert capture([-100., -102., -98., -100., -100., -100.]).finish() == -100.


def test_tare_rejects_unstable_load() -> None:
    assert capture([0., 0., 150., 0., 0., 0.]).finish() is None


def test_tare_rejects_gap_and_missing_edges() -> None:
    result = TareCapture(1., 1.2, 100., .05)
    for t in (1., 1.01, 1.02, 1.19, 1.2):
        result.note(Sample(t, 20.))
    assert result.finish() is None
    assert capture([20., 20., 20., 20.]).finish() is None


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> FilamentForce:
    monitor = FilamentForce.__new__(FilamentForce)
    extruder = Mock()
    extruder.get_heater.return_value.can_extrude = True
    extruder.get_heater.return_value.get_status.return_value = {
        "target": 400., "temperature": 400.,
    }
    extruder.find_past_position.return_value = 0.
    toolhead = Mock()
    toolhead.get_extruder.return_value = extruder
    toolhead.check_busy.return_value = (9., 10., True)
    toolhead.get_position.return_value = [0., 0., 1., 0.]
    move = Mock()
    move.set_move_transform.return_value = toolhead
    stats = SimpleNamespace(filename="same.gcode", print_start_time=1., state="printing")
    hardware = {"toolhead": toolhead, "gcode_move": move, "print_stats": stats}
    reactor = Mock()
    reactor.monotonic.return_value = 10.
    gcode = Mock()
    gcode.error.side_effect = lambda msg: RuntimeError(msg)
    monkeypatch.setattr(monitor, "reactor", reactor, raising=False)
    monkeypatch.setattr(monitor, "gcode", gcode, raising=False)
    monkeypatch.setattr(monitor, "printer", Mock(lookup_object=lambda key, default=None:
                                             hardware.get(key, default)), raising=False)
    monkeypatch.setattr(monitor, "_load_cell", Mock(), raising=False)
    monkeypatch.setattr(monitor, "_arm", Mock())
    monkeypatch.setattr(monitor, "_estimated_print_time", lambda now: now, raising=False)
    monitor._extruder = extruder
    monitor._tare_job = ("same.gcode", 1.)
    monitor._tare_capture = None
    monitor._diag = FreeAirDiagnostic()
    monitor._recovery = Recovery()
    monitor._pause_context = PauseContext()
    monitor._window = EWindowAccumulator(7., .05)
    monitor._sample_health = SampleHealth()
    monitor.actions = Mock(pending_recheck=False)
    monitor.actions.print_stats_state.side_effect = lambda: stats.state
    monitor._diag_generation = 0
    monitor.enabled = True
    monitor._armed = False
    monitor._preflight_active = False
    monitor._e_idle_since = 9.
    monitor._unretract_remaining = 0.
    monitor._resume_capture = None
    monitor._spike = Mock(active=False)
    monitor._cal = Mock(active=False)
    monitor._client_attached = False
    monitor._triggering = monitor.suppress = False
    monitor.tare_duration = 1.
    monitor.tare_reference_g = -2000.
    monitor.tare_reference_tolerance_g = monitor.baseline_max_span_g = 100.
    monitor.window_max_sample_gap_s = .05
    monitor.sensor_timeout_s = 2.
    monitor._protection_queued = False
    monitor.sample_max_age_s = 1.
    monitor.oh_shit_force = 4000.
    monitor.jam_dwell_s = .15
    monitor._unlock_baseline()
    return monitor


def command(*, check: int = 0) -> Mock:
    gcmd = Mock()
    gcmd.get_int.side_effect = lambda name, *_args, **_opts: {"CONFIRM": 1, "CHECK": check}[name]
    gcmd.error.side_effect = lambda msg: RuntimeError(msg)
    return gcmd


def samples(host: FilamentForce, load_g: float) -> None:
    reactor = cast(Mock, host.reactor)
    for i in range(101):
        t = 10. + i / 100.
        reactor.monotonic.return_value = t
        host._force_client({"data": [[t, load_g]]})


def test_stable_residual_load_cannot_be_used_as_tare(host: FilamentForce) -> None:
    cast(Mock, host.reactor).pause.side_effect = lambda _deadline: samples(host, -500.)
    with pytest.raises(RuntimeError, match="outside the calibrated unloaded tare range"):
        host.cmd_FILAMENT_FORCE_TARE(command())
    assert not host._force_ref_locked
    assert host._tare_capture is None
    assert not host._force_client({})
    assert not host._client_attached


def test_idle_force_stream_cannot_silently_lock_tare(host: FilamentForce) -> None:
    samples(host, -500.)
    assert not host._force_ref_locked


def test_print_guard_blocks_first_forward_e_then_preserves_tare_on_resume(
    host: FilamentForce, monkeypatch: pytest.MonkeyPatch,
) -> None:
    guard = PrintExtrusionGuard(host)
    pos = [0., 0., 1., 0.5]
    with pytest.raises(RuntimeError, match="requires a qualified tare"):
        guard.move(pos, 1.)
    guard.downstream.move.assert_not_called()

    cast(Mock, host.reactor).pause.side_effect = lambda _deadline: samples(host, -2000.)
    host.cmd_FILAMENT_FORCE_TARE(command())
    assert host._force_ref == -2000.
    guard.move(pos, 1.)
    guard.downstream.move.assert_called_once_with(pos, 1.)

    guard.stats.state = "paused"
    host._sync_tare_job()
    guard.stats.state = "printing"
    host._sync_tare_job()
    assert host._force_ref_locked
    assert host._seen_forward_e

    original_reset = host._unlock_baseline
    monkeypatch.setattr(host, "_handle_job_reset", Mock(side_effect=original_reset))
    guard.stats.print_start_time = 2.
    with pytest.raises(RuntimeError, match="requires a qualified tare"):
        guard.move(pos, 1.)
    cast(Mock, host._handle_job_reset).assert_called_once()
    assert not host._force_ref_locked
    assert not host._seen_forward_e


def test_check_reports_unloaded_reference_without_locking(host: FilamentForce) -> None:
    host.tare_reference_g = None
    cast(Mock, host.reactor).pause.side_effect = lambda _deadline: samples(host, -2000.)
    gcmd = command(check=1)
    host.cmd_FILAMENT_FORCE_TARE(gcmd)
    gcmd.respond_info.assert_called_once_with(
        "filament_force: measured unloaded reference -2000.000g (CHECK=1)")
    assert not host._force_ref_locked


def test_preflight_rejects_stalled_stream_before_heat_wait(host: FilamentForce) -> None:
    reactor = cast(Mock, host.reactor)
    reactor.pause.side_effect = lambda deadline: setattr(reactor.monotonic, "return_value", deadline)
    host._sample_health.note(9.99, 9.99)
    with pytest.raises(RuntimeError, match="no new load cell samples"):
        host.cmd_FILAMENT_FORCE_PREFLIGHT(command())
    assert reactor.monotonic() == 11.
    assert not host._force_ref_locked
    cast(Mock, host.gcode).run_script_from_command.assert_not_called()


def test_preflight_initializes_missing_total_without_seeking(host: FilamentForce, monkeypatch):
    import os
    stats = host.printer.lookup_object("print_stats")
    sd = Mock()
    monkeypatch.setattr(os, "pread", Mock(return_value=b"; total layer number: 102\r\n"), raising=False)
    monkeypatch.setattr(host.printer, "lookup_object", lambda name, default=None: (
        {"virtual_sdcard": sd, "print_stats": stats}.get(name, default)))
    def batch(now):
        cast(Mock, host.reactor).monotonic.return_value = now
        host._sample_health.note(now, now)
    cast(Mock, host.reactor).pause.side_effect = batch
    host.cmd_FILAMENT_FORCE_PREFLIGHT(command())
    stats.info_total_layer = 111
    host.cmd_FILAMENT_FORCE_PREFLIGHT(command())
    cast(Mock, host.gcode).run_script_from_command.assert_called_once_with(
        "SET_PRINT_STATS_INFO TOTAL_LAYER=102")
    cast(Mock, host._load_cell).add_client.assert_called_once()
    sd.current_file.seek.assert_not_called()
    assert not host._force_ref_locked


def test_stale_after_tare_blocks_first_extrusion(host: FilamentForce) -> None:
    guard = PrintExtrusionGuard(host)
    host._force_ref_locked = True
    host._sample_health.note(7., 7.)
    with pytest.raises(RuntimeError, match="fresh force"):
        guard.move([0., 0., 1., 1.], 1.)
    guard.downstream.move.assert_not_called()


def test_probe_isolation_and_tare_lifecycle(host: FilamentForce) -> None:
    # Exercise the real arm path instead of the fixture spy.
    delattr(host, "_arm")
    host._poll_timer = Mock()
    reactor = cast(Mock, host.reactor)
    sensor = cast(Mock, host._load_cell)
    host._handle_printing(0.)
    sensor.add_client.assert_not_called()

    def batch(now: float) -> None:
        reactor.monotonic.return_value = now
        assert host._force_client({"data": [[now, -2000.]]})

    reactor.pause.side_effect = batch
    reactor.monotonic.return_value = 1.
    host.cmd_FILAMENT_FORCE_PREFLIGHT(command())
    assert not host._force_client({})
    assert not host._client_attached
    host._handle_printing(1.)
    assert not host._armed
    reactor.update_timer.assert_not_called()

    reactor.monotonic.return_value = 10.
    reactor.pause.side_effect = lambda _: samples(host, -2000.)
    host.cmd_FILAMENT_FORCE_TARE(command())
    assert host._armed and host._client_attached
    assert sensor.add_client.call_count == 2
    reactor.update_timer.assert_called_with(host._poll_timer, reactor.NOW)
    host._disarm()
    host._handle_printing(2.)
    assert host._armed and sensor.add_client.call_count == 2
    host._unlock_baseline()
    assert not host._armed and not host._force_client({})
    reactor.update_timer.assert_called_with(host._poll_timer, reactor.NEVER)


def test_check_only_does_not_start_monitor(host: FilamentForce) -> None:
    cast(Mock, host.reactor).pause.side_effect = lambda _: samples(host, -2000.)
    host.cmd_FILAMENT_FORCE_TARE(command(check=1))
    cast(Mock, host._arm).assert_not_called()
    assert not host._force_ref_locked and not host._force_client({})
