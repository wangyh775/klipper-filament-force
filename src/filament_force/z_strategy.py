"""
# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.
"""

"""Pure Z correction amount selection; no motion or model mutation.

The existing fixed step is retained exactly. Future strategies belong here,
not in the recovery executor or the force model.
"""


def fixed_step(*, step_mm: float, applied_mm: float, max_total_mm: float) -> float | None:
    if applied_mm + step_mm > max_total_mm + 1e-8:
        return None
    return step_mm
