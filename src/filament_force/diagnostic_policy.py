"""Select speeds for diagnostic extrusion without printer dependencies."""


def select_pulse(configured_speed: float, minimum_pulse: float, *,
                 match_speed: bool, incident_speed: float) -> tuple[float, float]:
    speed = select_diagnostic_speed(configured_speed, match_speed=match_speed,
                                    incident_speed=incident_speed)
    return speed, max(minimum_pulse, speed * 0.5)


def select_diagnostic_speed(configured_speed: float, *, match_speed: bool,
                            incident_speed: float) -> float:
    if match_speed and incident_speed > 0:
        return min(configured_speed, max(0.5, incident_speed))
    return configured_speed
