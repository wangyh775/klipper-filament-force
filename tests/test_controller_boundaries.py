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
