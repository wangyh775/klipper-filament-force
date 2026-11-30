from filament_force.events import event_manifest
from filament_force_events import KINDS


def test_public_manifest_matches_named_notifications() -> None:
    manifest = event_manifest()
    assert manifest["schema"] == 1
    assert set(manifest["events"]) == set(KINDS)
    assert manifest["events"]["pause"]["severity"] == "warning"
    assert manifest["events"]["resume"]["severity"] == "info"


def test_manifest_is_independent_of_history_and_mutation() -> None:
    manifest = event_manifest()
    manifest["events"].clear()
    assert len(event_manifest()["events"]) == len(KINDS)
    assert event_manifest(False) == {"schema": 1, "events": {}}
