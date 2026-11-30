"""Z correction transaction independent of recovery decision and motion macros."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, cast
from .recovery import shifted_pause_state
from .z_ownership import ZOwnership
from .first_layer import FirstLayerZControl


def prepare_correction(old_state: object, step: float, *,
                       position: Callable[[], tuple[float | None, bool]],
                       limits: Callable[[], tuple[float, float]]) -> tuple[dict[str, object], float]:
    z, homed = position()
    if not homed or z is None:
        raise ValueError("Z not homed")
    updated = shifted_pause_state(old_state, step)
    saved = cast(dict[str, list[float]], updated)
    expected = saved["homing_position"][2]
    lower, upper = limits()
    if not lower <= saved["last_position"][2] <= upper:
        raise ValueError("shifted pause position outside Z limits")
    return updated, expected


def stage_correction(owned: ZOwnership, states: Any, old_state: object,
                     updated: dict[str, object], expected_origin: float | None,
                     step: float, origin: Callable[[], float | None]) -> None:
    if not isinstance(states, dict) or states.get("PAUSE_STATE") is not old_state:
        raise RuntimeError("pause state changed during resume preparation")
    previous = origin()
    if expected_origin is None:
        raise RuntimeError("corrected Z origin unavailable")
    owned.stage(previous, expected_origin, step)
    states["PAUSE_STATE"] = updated


def commit_correction(owned: ZOwnership, ctl: FirstLayerZControl,
                      origin: Callable[[], float | None], now: Callable[[], float]) -> None:
    step = owned.staged_step
    owned.commit(origin())
    ctl.record_adjustment(now(), step)


def reconcile_correction(owned: ZOwnership, ctl: FirstLayerZControl, states: Any,
                         old_state: object, updated: object,
                         origin: Callable[[], float | None], now: Callable[[], float]) -> None:
    if owned.staged_step:
        try:
            actual = origin()
            if owned.matches_expected(actual):
                step = owned.staged_step
                owned.commit(actual)
                ctl.record_adjustment(now(), step)
            elif (owned.matches_before(actual) and isinstance(states, dict)
                  and (states.get("PAUSE_STATE") is updated
                       or states.get("PAUSE_STATE") is old_state)):
                states["PAUSE_STATE"] = old_state
                owned.rollback(actual)
            else:
                owned.mark_uncertain()
        except Exception:
            owned.mark_uncertain()
            logging.exception("filament_force cannot resolve staged Z correction")
