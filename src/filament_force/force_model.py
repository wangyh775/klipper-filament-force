# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.

"""Pure rolling statistical force model; no detection, motion or Klippy imports."""
from __future__ import annotations

import math
import statistics
from collections import deque
from collections.abc import Sequence
from typing import Deque, NamedTuple, Protocol

DEFAULT_SPEED_BIN_EDGES: tuple[float, ...] = (1.0, 2.0, 4.0, 7.0)


class MeanStdev(NamedTuple):
    mean: float
    stdev: float


def normalise_speed_bin_edges(edges: Sequence[float]) -> tuple[float, ...]:
    """Interior edges; bin i is [prev, edge) with 0 / +inf sentinels."""
    out = tuple(float(e) for e in edges)
    if not out:
        raise ValueError("speed_bins needs at least one interior edge")
    prev = 0.0
    for edge in out:
        if not math.isfinite(edge) or edge <= prev:
            raise ValueError(
                "speed_bins must be strictly increasing and positive"
            )
        prev = edge
    return out


def speed_bin_count(edges: Sequence[float]) -> int:
    return len(edges) + 1


def speed_bin_index(e_speed: float, edges: Sequence[float]) -> int:
    """Hard-assign e_speed to a learn bin.

    Bin i is ``[edge[i-1], edge[i])`` with sentinels 0 and +inf. Interior
    ``edges`` are e.g. ``(1.0, 2.0, 4.0, 7.0)``. Jam HIGH scoring uses
    this same assignment via ``expected_force_stats``.
    """
    spd = max(0.0, float(e_speed))
    for i, edge in enumerate(edges):
        if spd < edge:
            return i
    return len(edges)


class ForceStatistics(Protocol):
    """Read-only statistics contract shared by models and legacy adapters."""

    @property
    def learned(self) -> bool: ...

    def mean_stdev(self) -> MeanStdev: ...


def expected_force_stats(
    bins: Sequence[ForceStatistics],
    e_speed: float,
    edges: Sequence[float],
) -> MeanStdev | None:
    """Healthy mean/stdev of the assigned speed bin, or None if unlearned.

    NB: do not interpolate across neighbouring bins. Slow bins sit at a
    lower force than infill; a lerp toward that neighbour trips healthy
    extrusion near the bin edge as HIGH. Ceiling: within-bin speed spread
    still uses one mean. Split bins or a flow-aware band if that bites.
    """
    if not bins:
        return None
    i = speed_bin_index(e_speed, edges)
    if i >= len(bins):
        i = len(bins) - 1
    if not bins[i].learned:
        return None
    return bins[i].mean_stdev()


class RollingForceHistory:
    """Storage and statistics only; the caller decides which windows to admit."""

    def __init__(self, history_n: int, min_learn_windows: int) -> None:
        self.history_n = max(1, history_n)
        self.min_learn_windows = max(1, min_learn_windows)
        self.updates = 0
        self.windows: Deque[float] = deque(maxlen=self.history_n)

    @property
    def window_count(self) -> int:
        return len(self.windows)

    @property
    def learned(self) -> bool:
        return self.window_count >= self.min_learn_windows

    def mean_stdev(self) -> MeanStdev:
        if not self.windows:
            return MeanStdev(0.0, 0.0)
        vals = list(self.windows)
        mean = statistics.fmean(vals)
        stdev = statistics.pstdev(vals) if len(vals) > 1 else 0.0
        return MeanStdev(mean, stdev)

    def reset(self) -> None:
        self.windows.clear()

    def append(self, level_g: float) -> None:
        self.windows.append(level_g)
        self.updates += 1
