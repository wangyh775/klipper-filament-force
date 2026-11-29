"""Stable internal macro names and logging format."""

JAM_ACTION = "FILAMENT_FORCE_JAM_ACTION"
CONFIRMED_JAM_ACTION = "FILAMENT_FORCE_CONFIRMED_JAM_ACTION"
PAUSE_ACTION = "FILAMENT_FORCE_PAUSE_ACTION"
RESUME_ACTION = "FILAMENT_FORCE_RESUME_ACTION"


def ff_line(ev: str, fields: dict[str, object]) -> str:
    """One parsable klippy.log line: filament_force ev=... k=v ..."""
    parts = [f"filament_force ev={ev}"]
    for key, value in fields.items():
        parts.append(f"{key}={'-' if value is None else value}")
    return " ".join(parts)

