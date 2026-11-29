# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.

"""Existing learning admission rules, independent of statistics and detection.

Only admission is separated here. No new layer, motion or convergence gates
are enabled; preserve the existing model semantics.
"""
from __future__ import annotations

from .force_model import RollingForceHistory


def admit_history_window(*, allowed: bool, learned: bool, normal: bool,
                         level_g: float, mean_g: float) -> bool:
    if not allowed:
        return False
    if not learned:
        return True
    return normal and level_g >= mean_g * 0.9


def admit_cross_reference(*, allowed: bool, speed_normal: bool = True,
                          runout_low: bool = False) -> bool:
    return allowed and speed_normal and not runout_low


def admit_restored_window(*, allowed: bool, pending_validation: bool) -> bool:
    return allowed and not pending_validation


def update_history(model: RollingForceHistory, *, allowed: bool, learned: bool,
                   normal: bool, level_g: float, mean_g: float) -> None:
    """The learning layer alone applies the unchanged admission rule."""
    if admit_history_window(allowed=allowed, learned=learned, normal=normal,
                            level_g=level_g, mean_g=mean_g):
        model.append(level_g)
