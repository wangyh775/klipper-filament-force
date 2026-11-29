"""Best-effort local event publication and native notification adapter.
Host is the legacy Klippy adapter; no direct dependency on another controller.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .filament_force import FilamentForce
    from klippy.configfile import ConfigWrapper
    from klippy.gcode import GCodeCommand


def _publish_event(self: FilamentForce, kind: str, **fields: Any) -> dict[str, Any] | None:
    if not getattr(self, "event_enabled", False):
        return None
    try:
        fields.setdefault("filename", self._incident_filename)
        event = self._event_journal.emit(
            kind, host_monotonic_s=self.reactor.monotonic(),
            incident_id=self._incident_id, **fields)
        # Native Klippy listeners are notified outside the fault action.
        # Exceptions in observers must not prevent PAUSE.
        self.reactor.register_callback(
            lambda _t: self._notify_event(kind, event))
        return event
    except Exception:
        logging.exception("filament_force event telemetry failed")
        return None


def _notify_event(self: FilamentForce, kind: str, event: dict[str, Any]) -> None:
    try:
        self.printer.send_event("filament_force:" + kind, event)
    except Exception:
        logging.exception("filament_force event listener failed")

