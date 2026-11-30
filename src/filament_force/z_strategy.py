# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.

"""Pure Z correction amount selection; no motion or model mutation."""
from collections.abc import Callable
from dataclasses import dataclass
from math import floor, isfinite

MAX_STEP_MM = 0.05


@dataclass(frozen=True)
class ZAdjustment:
    fixed_mm: float
    force_g: float
    expected_g: float | None
    force_slope_g_per_mm: float | None


def force_error(adjustment: ZAdjustment) -> float:
    actual, expected, slope = (adjustment.force_g, adjustment.expected_g,
                               adjustment.force_slope_g_per_mm)
    if (expected is None or slope is None or slope <= 0
            or not all(isfinite(value) for value in (actual, expected, slope))):
        return 0.0
    return (actual - expected) / slope


Z_STRATEGIES: dict[str, Callable[[ZAdjustment], float]] = {
    "fixed": lambda adjustment: adjustment.fixed_mm,
    "force_error": force_error,
}


def select_step(name: str, adjustment: ZAdjustment, remaining_mm: float) -> float | None:
    requested = Z_STRATEGIES[name](adjustment)
    if not isfinite(requested) or not isfinite(remaining_mm):
        return None
    step = floor(min(requested, MAX_STEP_MM, remaining_mm) * 1e6 + 1e-9) / 1e6
    return step if step > 0 else None


def fixed_step(*, step_mm: float, applied_mm: float, max_total_mm: float) -> float | None:
    if applied_mm + step_mm > max_total_mm + 1e-8:
        return None
    return step_mm
