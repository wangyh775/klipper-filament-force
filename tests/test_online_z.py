from contextlib import nullcontext
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest

from filament_force.band_detection import TripKind
from filament_force.context import LayerTimeline, OperatingContext
from filament_force.detection_pipeline import ToolForceBook
from filament_force.fault_controller import _trip
from filament_force.filament_force import FilamentForce
from filament_force.first_layer import FirstLayerZControl
from filament_force.online_z import TripObservation, queue_trip
from filament_force.recovery import Recovery
from filament_force.strategies import StatisticalConfig, make_speed_bin_source, make_statistical
from filament_force.z_ownership import ZOwnership
from filament_force.z_strategy import ZAdjustment, select_step


def test_layer_marks_follow_motion_instead_of_parser_and_expire_at_job_reset():
    layers = LayerTimeline()
    callbacks = []
    layers.mark(1, callbacks.append)
    layers.mark(2, callbacks.append)
    callbacks[0](10.0)
    callbacks[1](15.0)
    assert layers.queued_layer == 2
    assert layers.at(14.5) == 1
    assert layers.window(11.0, 14.0) == 1
    assert layers.window(14.0, 16.0) is None
    layers.mark(3, callbacks.append)
    layers.clear()
    callbacks[2](20.0)
    assert layers.at(21.0) is None


def test_force_error_uses_expected_force_and_respects_both_caps():
    observation = ZAdjustment(.05, 850., 650., 10000.)
    assert select_step("force_error", observation, .15) == .02
    assert select_step("force_error", observation, .011) == .011
    assert select_step("fixed", observation, .03) == .03
    assert select_step("force_error", ZAdjustment(.05, 850., 100., 1000.), .15) == .05
    assert select_step("force_error", ZAdjustment(.05, 850., 800., None), .15) is None


def test_learning_gate_leaves_detection_active_with_existing_reference():
    book = ToolForceBook(1, 16, 3)
    strategy = make_statistical(make_speed_bin_source(book, (), {}, -1),
                                StatisticalConfig(confirm_windows=1), allow_learning=True)
    closed = OperatingContext(-1, 1., .8, False, layer=1, learning_allowed=False)
    opened = OperatingContext(-1, 2., .8, False, layer=2, learning_allowed=True)
    for _ in range(3):
        strategy.observe_window(300., closed)
    assert not book.bins[0].windows and not book.runout.windows
    for _ in range(3):
        strategy.observe_window(300., opened)
    assert book.bins[0].learned and book.runout.learned
    assert strategy.observe_window(600., closed).trip is not None
    assert list(book.bins[0].windows) == [300.] * 3


def online_host(layer: int = 2, limit: int = 3):
    clock = Mock()
    clock.now = 10.0
    reactor = Mock()
    reactor.monotonic.side_effect = lambda: clock.now
    reactor.pause.side_effect = lambda now: setattr(clock, "now", now)
    origin = [0.0]
    extruder = object()
    ready = {"axis_maximum": SimpleNamespace(z=100.)}
    toolhead = Mock()
    toolhead.get_status.return_value = ready
    toolhead.get_position.return_value = (0., 0., .4, 0.)
    toolhead.get_extruder.return_value = extruder
    toolhead.get_last_move_time.side_effect = lambda: clock.now + .1
    gcode = Mock()
    gcode.get_mutex.side_effect = nullcontext

    def apply(command: str):
        step = float(command.split()[1].split("=")[1])
        origin[0] += step

    gcode.run_script_from_command.side_effect = apply
    layers = LayerTimeline()
    layers.mark(layer, lambda boundary: boundary(0.))
    host = SimpleNamespace(_diag_generation=0, _triggering=False, _queued_trip=None,
        gcode=gcode, reactor=reactor, _handle_trip=Mock(),
        actions=SimpleNamespace(pending_recheck=False, is_printing=lambda: True),
        _online_z=None, _online_z_after=None, _online_z_healthy=None, _layers=layers,
        first_layer=FirstLayerZControl(enabled=True, step_mm=.05, cooldown_s=0.),
        _z_ownership=ZOwnership(), enabled=True, suppress=False, _force_ref_locked=True,
        _recovery=Recovery(), z_adjust_first_layers=limit, first_layer_z_max_total=.15,
        z_adjust_statistical_strategy="force_error", z_adjust_force_slope_g_per_mm=10000.,
        printer=SimpleNamespace(lookup_object=lambda *_: toolhead),
        _first_layer_z_position=lambda: (.4, True), _current_z_origin=lambda: origin[0],
        _estimated_print_time=lambda now: now, _extruder=extruder, active_tool=-1,
        recovery_verify_timeout=60.0, _window=Mock(), _book_for=Mock(),
        _primary_statistical={}, _primary_absolute=Mock(), _publish_event=Mock())
    host._trip = lambda *args, **options: _trip(cast(FilamentForce, host), *args, **options)
    return host, clock


def test_absolute_takes_priority_and_budget_is_spent_only_after_motion():
    host, clock = online_host()
    printer = cast(FilamentForce, host)
    observed = TripObservation(clock.now, 2, 2., 300.)
    queue_trip(printer, TripKind.JAM, "band", source="band", force_g=800., observation=observed)
    queue_trip(printer, TripKind.JAM, "hard", source="hard", force_g=4100., observation=observed)
    assert host.reactor.register_callback.call_count == 1
    host.reactor.register_callback.call_args.args[0](clock.now)
    assert host._online_z.trip.source == "hard"
    assert host.first_layer.adjustments == 0
    host._window.reset.assert_not_called()
    host.reactor.register_callback.call_args.args[0](clock.now)
    host._window.reset.assert_called_once()
    assert host._z_ownership.applied_mm == .05
    assert host.first_layer.adjustments == 1
    assert host._online_z_after == pytest.approx(10.1)
    host._handle_trip.assert_not_called()


def test_two_sources_share_budget_and_next_high_uses_pause_path():
    host, clock = online_host()
    for source, level, expected in [("band", 550., 300.), ("hard", 4100., None),
                                    ("hard", 4100., None)]:
        host._trip(TripKind.JAM, "jam", source=source, force_g=level,
                   observation=TripObservation(clock.now + .01, 2, 2., expected))
        host.reactor.register_callback.call_args.args[0](clock.now)
    assert host.first_layer.adjustments == 3
    assert host._z_ownership.applied_mm == .125
    assert host.first_layer.applied_mm == .125
    host._trip(TripKind.JAM, "jam", source="hard", force_g=4100.,
               observation=TripObservation(clock.now + .01, 2, 2.))
    host._handle_trip.assert_called_once()
    assert host.gcode.run_script_from_command.call_count == 3


def test_future_moves_outside_first_n_layers_use_pause_path():
    host, clock = online_host(layer=3, limit=2)
    host._trip(TripKind.JAM, "jam", source="hard", force_g=4100.,
               observation=TripObservation(clock.now, 2, 2.))
    host.gcode.run_script_from_command.assert_not_called()
    host._handle_trip.assert_called_once()


def test_early_jam_preserves_learning_validation_and_runout():
    book = ToolForceBook(1, 16, 3)
    pending = {}
    strategy = make_statistical(make_speed_bin_source(book, (), pending, -1),
                                StatisticalConfig(confirm_windows=1), allow_learning=True)
    normal = OperatingContext(-1, 1., .8, False, layer=1)
    for _ in range(3):
        strategy.observe_window(300., normal)
    pending[(-1, 0)] = 0
    early = OperatingContext(-1, 2., .8, False, layer=2, ignore_jam=True)
    for _ in range(3):
        assert strategy.observe_window(300., early).trip is None
    assert not pending
    assert strategy.observe_window(300., early).trip is None
    assert strategy.observe_window(600., early).trip is None
    assert strategy.observe_window(20., early).trip is not None
    assert list(book.bins[0].windows) == list(book.runout.windows) == [300.] * 4
    assert strategy.observe_window(600., OperatingContext(-1, 3., .8, False, layer=4)).trip is not None


@pytest.mark.parametrize("learning,allowed", [(False, True), (True, False), (True, True)])
def test_jam_exemption_respects_learning_gates(learning, allowed):
    book = ToolForceBook(1, 16, 3)
    strategy = make_statistical(make_speed_bin_source(book, (), {}, -1),
                                StatisticalConfig(model_learning=learning), allow_learning=True)
    context = OperatingContext(-1, 1., .8, False, layer=1, learning_allowed=allowed,
                               ignore_jam=True)
    strategy.observe_window(300., context)
    assert bool(book.bins[0].windows) == (learning and allowed)
    assert bool(book.runout.windows) == (learning and allowed)
