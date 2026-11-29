"""B–F extraction contracts, in addition to the existing transaction tests."""
from filament_force.incident import IncidentContext
from filament_force.model_codec import ToolSnapshot, encode_snapshot, decode_snapshot
from filament_force.model_store import decode
from filament_force.filament_force import FilamentForce
from filament_force import protection_controller, fault_controller, diagnostic_controller, recovery_controller, model_lifecycle, event_adapter


def test_incident_identity_is_independent_of_telemetry() -> None:
    state = IncidentContext(generation=7)
    state.begin()
    assert state.local_generation == 7 and state.event_id is None
    state.event_id = "boot:1"
    state.generation += 1
    assert state.local_generation == 7
    state.end()
    assert state.local_generation is None


def test_legacy_fields_share_incident_context() -> None:
    host = FilamentForce.__new__(FilamentForce)
    host._diag_generation = 3
    host._incident_speed = 1.5
    host._incident_state.begin()
    host._incident_id = "boot:2"
    assert host._incident_state.generation == 3
    assert host._incident_state.local_generation == 3
    assert host._incident_state.speed == 1.5
    assert host._incident_state.event_id == "boot:2"


def test_codec_validates_without_detector_state() -> None:
    profile: dict[str, object] = {"profile": "PEEK"}
    original = ToolSnapshot(((500., 510.), ()), (500., 510.))
    payload = encode_snapshot({-1: original}, profile)
    loaded = decode_snapshot(payload, profile, n_bins=2, history_n=8)
    assert loaded.state == "loaded" and loaded.tools[-1] == original
    runtime = decode(payload, profile, n_bins=2, history_n=8, min_learn_windows=2)
    assert list(runtime.books[-1].bins[0].windows) == [500., 510.]
    assert runtime.books[-1].jam_streak == 0
    assert decode_snapshot(payload, profile, n_bins=3, history_n=8).state == "incompatible"


def test_execution_modules_have_distinct_entrypoints() -> None:
    assert protection_controller._protection_watchdog.__module__.endswith("protection_controller")
    assert fault_controller._ensure_fault_pause.__module__.endswith("fault_controller")
    assert diagnostic_controller.cmd_FILAMENT_FORCE_DIAGNOSE.__module__.endswith("diagnostic_controller")
    assert recovery_controller._resume_after_diagnosis.__module__.endswith("recovery_controller")
    assert model_lifecycle._queue_model_save.__module__.endswith("model_lifecycle")
    assert event_adapter._publish_event.__module__.endswith("event_adapter")


def test_hard_force_dwell_is_independent_of_model() -> None:
    from filament_force.protection import hard_force_transition
    def observe(since: float | None, time: float, force: float, eligible: bool = True):
        return hard_force_transition(since, time, eligible=eligible, force_g=force,
                                     limit_g=4000., dwell_s=.15)
    assert observe(None, 0., 4000.) == (0., False)
    assert observe(0., .1, 4100.) == (0., False)
    assert observe(0., .15, 4100.) == (None, True)
    assert observe(0., .2, 3999.) == (None, False)
    assert observe(0., .2, 4100., False) == (None, False)


def test_diagnostic_pulse_selection_preserves_speed_and_length() -> None:
    from filament_force.diagnostic_policy import select_pulse
    assert select_pulse(3., .5, match_speed=False, incident_speed=1.) == (3., 1.5)
    assert select_pulse(3., .5, match_speed=True, incident_speed=.2) == (.5, .5)
    assert select_pulse(3., .5, match_speed=True, incident_speed=4.) == (3., 1.5)


def test_z_transaction_stages_and_reconciles_without_recovery_host() -> None:
    from filament_force.z_transaction import prepare_correction, stage_correction, reconcile_correction
    from filament_force.z_ownership import ZOwnership
    from filament_force.first_layer import FirstLayerZControl
    old = {"base_position": [0., 0., 0., 0.], "homing_position": [0., 0., .1, 0.],
           "last_position": [0., 0., .2, 0.]}
    updated, expected = prepare_correction(old, .02, position=lambda: (.2, True),
                                           limits=lambda: (0., 10.))
    states = {"PAUSE_STATE": old}
    owned, ctl = ZOwnership(), FirstLayerZControl(enabled=True)
    stage_correction(owned, states, old, updated, expected, .02, lambda: .1)
    assert owned.staged_step == .02 and states["PAUSE_STATE"] is updated
    reconcile_correction(owned, ctl, states, old, updated, lambda: .1, lambda: 1.)
    assert owned.staged_step == 0 and states["PAUSE_STATE"] is old
    assert ctl.adjustments == 0
    stage_correction(owned, states, old, updated, expected, .02, lambda: .1)
    reconcile_correction(owned, ctl, states, old, updated, lambda: expected, lambda: 2.)
    assert owned.staged_step == 0 and owned.applied_mm == .02 and ctl.adjustments == 1


def test_g_direct_bindings_keep_bound_callbacks_and_instance_override() -> None:
    from unittest.mock import Mock
    host = FilamentForce.__new__(FilamentForce)
    assert getattr(host._protection_watchdog, "__func__") is protection_controller._protection_watchdog
    assert getattr(host._handle_model_shutdown, "__func__") is fault_controller._handle_model_shutdown
    assert getattr(host.cmd_FILAMENT_FORCE_DIAGNOSE, "__func__") is diagnostic_controller.cmd_FILAMENT_FORCE_DIAGNOSE
    assert getattr(host._queue_model_save, "__func__") is model_lifecycle._queue_model_save
    override = Mock(return_value=True)
    host._ensure_fault_pause = override
    assert host._ensure_fault_pause("test")
    override.assert_called_once_with("test")


def test_g_pure_imports_do_not_load_runtime_adapter() -> None:
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src"
    script = """
import sys
sys.path.insert(0, sys.argv[1])
import filament_force
from filament_force import force_model, recovery, band_detection, protection
assert 'filament_force.filament_force' not in sys.modules
assert 'filament_force.detection_pipeline' not in sys.modules
assert 'filament_force.fault_controller' not in sys.modules
assert 'load_config' in dir(filament_force)
from filament_force import FilamentForce, load_config
from filament_force.filament_force import FilamentForce as Real, load_config as real_load
assert FilamentForce is Real and load_config is real_load
"""
    subprocess.run([sys.executable, "-c", script, str(root)], check=True)
