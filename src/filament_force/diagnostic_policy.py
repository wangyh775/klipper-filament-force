"""Pure existing diagnostic pulse selection; no printer or recovery execution."""


def select_pulse(configured_speed: float, minimum_pulse: float, *,
                 match_speed: bool, incident_speed: float) -> tuple[float, float]:
    speed = configured_speed
    if match_speed and incident_speed > 0:
        speed = min(configured_speed, max(0.5, incident_speed))
    return speed, max(minimum_pulse, speed * 0.5)
