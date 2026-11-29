# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.

"""Read-only statistical anomaly scoring; no learning or confirmation state."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from .force_model import ForceStatistics

class AnomalyKind(str, Enum):
    NONE = "none"
    LOW = "low"  # runout / slip
    HIGH = "high"  # jam / clog


class TripKind(str, Enum):
    """Filament-force pause reason (maps from AnomalyKind for band trips)."""

    RUNOUT = "runout"
    JAM = "jam"

    @classmethod
    def from_anomaly(cls, kind: AnomalyKind) -> TripKind | None:
        if kind is AnomalyKind.LOW:
            return cls.RUNOUT
        if kind is AnomalyKind.HIGH:
            return cls.JAM
        return None


@dataclass(frozen=True)
class BandResult:
    kind: AnomalyKind
    z_score: float
    mean: float
    stdev: float
    low_bound: float
    high_bound: float


def score_level(
    level_g: float,
    mean: float,
    stdev: float,
    *,
    high_sigma: float,
    min_delta_g: float,
    drop_ratio: float = 0.35,
    runout_max_level_g: float = 80.0,
    rel_stdev_floor: float = 0.08,
) -> BandResult:
    """Classify a window level against a tool's learned band.

    LOW (runout) is a sustained force drop: level must sit at or below
    both ``drop_ratio * mean`` and ``runout_max_level_g``. That blocks
    "relative low but still lots of force" false trips while catching
    true empties that collapse near zero.

    HIGH (jam) uses a sigma band with stdev floored by ``min_delta_g`` /
    ``rel_stdev_floor``.
    """
    stdev_eff = max(stdev, min_delta_g, abs(mean) * max(0.0, rel_stdev_floor))
    half_high = max(high_sigma * stdev_eff, min_delta_g * 0.5)
    high_bound = mean + half_high

    if mean < min_delta_g:
        low_bound = 0.0
    else:
        ratio_cap = mean * max(0.0, min(1.0, drop_ratio))
        abs_cap = max(0.0, runout_max_level_g)
        low_bound = min(ratio_cap, abs_cap)

    if stdev_eff > 1e-9:
        z_score = (level_g - mean) / stdev_eff
    elif mean > 1e-9:
        z_score = (level_g - mean) / mean
    else:
        z_score = 0.0

    if level_g <= low_bound and mean >= min_delta_g:
        kind = AnomalyKind.LOW
    elif level_g > high_bound:
        kind = AnomalyKind.HIGH
    else:
        kind = AnomalyKind.NONE
    return BandResult(kind, z_score, mean, stdev, low_bound, high_bound)


def score_reference(
    level_g: float, reference: ForceStatistics, *, high_sigma: float,
    min_delta_g: float, drop_ratio: float = 0.35,
    runout_max_level_g: float = 80.0,
) -> BandResult | None:
    """Score a mature reference without mutating it; None means unlearned."""
    if not reference.learned:
        return None
    stats = reference.mean_stdev()
    return score_level(level_g, stats.mean, stats.stdev,
                       high_sigma=high_sigma, min_delta_g=min_delta_g,
                       drop_ratio=drop_ratio, runout_max_level_g=runout_max_level_g)
