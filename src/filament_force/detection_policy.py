# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.

"""Statistical detection, confirmation and restored-reference validation.

Compatibility histories delegate storage/statistics to force_model and
admission to learning_policy. No printer IO.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Deque
from dataclasses import dataclass
from enum import Enum

from .force_model import RollingForceHistory, MeanStdev, expected_force_stats, speed_bin_index
from .learning_policy import (
    update_history, admit_cross_reference, admit_restored_window,
)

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


class ToolForceHistory:
    """Legacy facade composing model storage with detector-local state."""

    def __init__(self, history_n: int, min_learn_windows: int) -> None:
        self.model = RollingForceHistory(history_n, min_learn_windows)
        self.anomalous_streak = 0
        self.healthy_streak = 0
        self.last_level = 0.0
        self.last_z_score = 0.0
        self.last_kind = AnomalyKind.NONE
        self.suspect = False

    @property
    def history_n(self) -> int:
        return self.model.history_n

    @property
    def min_learn_windows(self) -> int:
        return self.model.min_learn_windows

    @property
    def windows(self) -> Deque[float]:
        return self.model.windows

    @property
    def window_count(self) -> int:
        return self.model.window_count

    @property
    def learned(self) -> bool:
        return self.model.learned

    def mean_stdev(self) -> MeanStdev:
        return self.model.mean_stdev()

    def append(self, level_g: float) -> None:
        self.model.append(level_g)

    def reset(self) -> None:
        self.model.reset()
        self.anomalous_streak = 0
        self.healthy_streak = 0
        self.last_level = 0.0
        self.last_z_score = 0.0
        self.last_kind = AnomalyKind.NONE
        self.suspect = False

    def observe(
        self,
        level_g: float,
        *,
        high_sigma: float,
        min_delta_g: float,
        confirm_windows: int,
        recover_windows: int,
        drop_ratio: float = 0.35,
        runout_max_level_g: float = 80.0,
        trip_low: bool = True,
        allow_learn: bool = True,
    ) -> AnomalyKind | None:
        """Ingest one scored window.

        Returns AnomalyKind.LOW when a trip should fire, else None.
        During learn mode, appends samples (if ``allow_learn``) and never
        trips. HIGH is scored by ``ToolForceBook`` against the assigned
        bin, not here.
        ``trip_low`` is False for per-bin histories (learn only).
        """
        self.last_level = level_g
        if not self.learned:
            update_history(self.model, allowed=allow_learn, learned=False,
                           normal=True, level_g=level_g, mean_g=0.0)
            self.last_kind = AnomalyKind.NONE
            self.last_z_score = 0.0
            return None

        stats = self.mean_stdev()
        band = score_level(
            level_g,
            stats.mean,
            stats.stdev,
            high_sigma=high_sigma,
            min_delta_g=min_delta_g,
            drop_ratio=drop_ratio,
            runout_max_level_g=runout_max_level_g,
        )
        self.last_z_score = band.z_score
        self.last_kind = band.kind

        kind = band.kind
        if kind is AnomalyKind.HIGH:
            kind = AnomalyKind.NONE
        if kind is AnomalyKind.LOW and not trip_low:
            kind = AnomalyKind.NONE

        if kind == AnomalyKind.NONE:
            self.healthy_streak += 1
            self.anomalous_streak = 0
            if self.suspect and self.healthy_streak >= recover_windows:
                self.suspect = False
                self.healthy_streak = 0
            # Do not learn downward drift or jams: only append NONE levels
            # that look like the current healthy band. HIGH still lands
            # here for trips, so band.kind (not kind) gates the append.
            update_history(self.model, allowed=allow_learn, learned=True,
                           normal=band.kind is AnomalyKind.NONE,
                           level_g=level_g, mean_g=stats.mean)
            return None

        self.suspect = True
        self.healthy_streak = 0
        self.anomalous_streak += 1
        if self.anomalous_streak >= confirm_windows:
            trip = kind
            self.anomalous_streak = 0
            self.suspect = False
            return trip
        return None


class ToolForceBook:
    """Per-tool: one history per e-speed bin plus a global runout history."""

    def __init__(
        self, n_bins: int, history_n: int, min_learn_windows: int
    ) -> None:
        self.n_bins = max(1, n_bins)
        self.history_n = history_n
        self.min_learn_windows = min_learn_windows
        self.bins: list[ToolForceHistory] = [
            ToolForceHistory(history_n, min_learn_windows)
            for _ in range(self.n_bins)
        ]
        self.runout = ToolForceHistory(history_n, min_learn_windows)
        self.last_bin = 0
        self.jam_streak = 0
        self.jam_healthy_streak = 0
        self.jam_suspect = False
        self.last_high_band: BandResult | None = None
        self.last_confirmation_time: float | None = None

    def reset(self) -> None:
        for hist in self.bins:
            hist.reset()
        self.runout.reset()
        self.last_bin = 0
        self.clear_streaks()
        self.last_high_band = None

    def clear_streaks(self) -> None:
        """Drop jam/runout confirm state; keep learned windows."""
        self.jam_streak = 0
        self.jam_healthy_streak = 0
        self.jam_suspect = False
        self.last_confirmation_time = None
        self.runout.anomalous_streak = 0
        self.runout.healthy_streak = 0
        self.runout.suspect = False
        for hist in self.bins:
            hist.anomalous_streak = 0
            hist.healthy_streak = 0
            hist.suspect = False

    def note_confirmation_time(self, eventtime: float, max_gap_s: float) -> bool:
        """Expire stale evidence without deleting any learned force history."""
        previous = self.last_confirmation_time
        expired = previous is not None and (
            eventtime < previous or eventtime - previous > max_gap_s
        )
        if expired:
            self.clear_streaks()
        self.last_confirmation_time = eventtime
        return expired

    def bin_hist(self, bin_i: int) -> ToolForceHistory:
        return self.bins[self._clamp_bin(bin_i)]

    def _clamp_bin(self, bin_i: int) -> int:
        if bin_i < 0:
            return 0
        if bin_i >= self.n_bins:
            return self.n_bins - 1
        return bin_i

    def _note_jam(
        self, kind: AnomalyKind, confirm_windows: int, recover_windows: int
    ) -> AnomalyKind | None:
        """Book-level HIGH confirm (not per-bin). None kind is bin-healthy."""
        if kind is AnomalyKind.HIGH:
            self.jam_suspect = True
            self.jam_healthy_streak = 0
            self.jam_streak += 1
            if self.jam_streak >= confirm_windows:
                self.jam_streak = 0
                self.jam_suspect = False
                return AnomalyKind.HIGH
            return None
        self.jam_healthy_streak += 1
        self.jam_streak = 0
        if self.jam_suspect and self.jam_healthy_streak >= recover_windows:
            self.jam_suspect = False
            self.jam_healthy_streak = 0
        return None

    def observe(
        self,
        raw_g: float,
        e_speed: float,
        edges: Sequence[float],
        *,
        short_bead: bool,
        high_sigma: float,
        min_delta_g: float,
        confirm_windows: int,
        recover_windows: int,
        drop_ratio: float = 0.35,
        runout_max_level_g: float = 80.0,
        trip_high: bool = True,
        allow_learn: bool = True,
    ) -> AnomalyKind | None:
        """Score one raw-gram window.

        Learn is per-bin. HIGH uses that bin's learned force; unlearned
        assigned bins never HIGH. LOW is global. Short beads skip
        scoring entirely (no learn, no HIGH, no LOW): post-travel windows
        are dominated by toolhead accel on the load cell. HIGH confirm is
        consecutive across bins; runout confirm is also consecutive across
        bins. Short / unlearned-HIGH skips leave the jam streak alone.
        ``trip_high`` False still scores the HIGH band (status / debug)
        but never confirms a sigma jam. oh_shit_force is elsewhere.
        """
        bin_i = self._clamp_bin(speed_bin_index(e_speed, edges))
        self.last_bin = bin_i
        if short_bead or not math.isfinite(raw_g) or not math.isfinite(e_speed):
            return None
        hist = self.bins[bin_i]
        # Evaluate both learned references before mutating either history.
        # A fault detected by one reference must not train the other.
        score_args = dict(
            high_sigma=high_sigma, min_delta_g=min_delta_g,
            drop_ratio=drop_ratio, runout_max_level_g=runout_max_level_g,
        )
        if hist.learned:
            stats = hist.mean_stdev()
            band = score_level(raw_g, stats.mean, stats.stdev, **score_args)
            allow_learn = admit_cross_reference(
                allowed=allow_learn, speed_normal=band.kind is AnomalyKind.NONE)
        if self.runout.learned:
            stats = self.runout.mean_stdev()
            band = score_level(raw_g, stats.mean, stats.stdev, **score_args)
            allow_learn = admit_cross_reference(
                allowed=allow_learn, runout_low=band.kind is AnomalyKind.LOW)
        hist.observe(
            raw_g,
            high_sigma=high_sigma,
            min_delta_g=min_delta_g,
            confirm_windows=confirm_windows,
            recover_windows=recover_windows,
            drop_ratio=drop_ratio,
            runout_max_level_g=runout_max_level_g,
            trip_low=False,
            allow_learn=allow_learn,
        )
        stats = expected_force_stats([history.model for history in self.bins], e_speed, edges)
        high_trip: AnomalyKind | None = None
        if stats is None:
            self.last_high_band = None
        else:
            band = score_level(
                raw_g,
                stats.mean,
                stats.stdev,
                high_sigma=high_sigma,
                min_delta_g=min_delta_g,
                drop_ratio=drop_ratio,
                runout_max_level_g=runout_max_level_g,
            )
            self.last_high_band = band
            if trip_high:
                high_kind = (
                    AnomalyKind.HIGH
                    if band.kind is AnomalyKind.HIGH
                    else AnomalyKind.NONE
                )
                high_trip = self._note_jam(
                    high_kind, confirm_windows, recover_windows
                )
        low_trip = self.runout.observe(
            raw_g,
            high_sigma=high_sigma,
            min_delta_g=min_delta_g,
            confirm_windows=confirm_windows,
            recover_windows=recover_windows,
            drop_ratio=drop_ratio,
            runout_max_level_g=runout_max_level_g,
            trip_low=True,
            allow_learn=allow_learn,
        )
        return high_trip or low_trip



def observe_restored(
    book: ToolForceBook,
    pending: dict[tuple[int, int], int],
    tool: int,
    raw_g: float,
    e_speed: float,
    edges: Sequence[float],
    *,
    short_bead: bool,
    high_sigma: float,
    min_delta_g: float,
    confirm_windows: int,
    recover_windows: int,
    drop_ratio: float,
    runout_max_level_g: float,
    trip_high: bool,
    eventtime: float | None = None,
    max_gap_s: float = 30.0,
    allow_learn: bool = True,
) -> AnomalyKind | None:
    """Score restored references without allowing a mismatch to replace them.

    Pending values >=0 count consecutive matching windows; negative values
    count consecutive mismatches. Each reference validates independently.
    A known speed bin takes precedence over the global runout mean for
    high force; the global mean spans speeds and is not a jam baseline.
    """
    if short_bead or not math.isfinite(raw_g) or not math.isfinite(e_speed):
        return None
    if eventtime is not None and book.note_confirmation_time(eventtime, max_gap_s):
        for key in pending:
            if key[0] == tool:
                pending[key] = 0
    index = speed_bin_index(e_speed, edges)
    hist = book.bin_hist(index)
    bin_key, runout_key = (tool, index), (tool, -1)
    keys = [key for key in (bin_key, runout_key) if key in pending]
    score_args = dict(
        high_sigma=high_sigma, min_delta_g=min_delta_g,
        drop_ratio=drop_ratio, runout_max_level_g=runout_max_level_g,
    )
    matches: dict[tuple[int, int], bool] = {}
    if bin_key in pending:
        stats = hist.mean_stdev()
        tolerance = max(3.0 * stats.stdev, min_delta_g, 0.15 * stats.mean)
        band = score_level(raw_g, stats.mean, stats.stdev, **score_args)
        matches[bin_key] = (
            abs(raw_g - stats.mean) <= tolerance
            and band.kind is AnomalyKind.NONE
        )
    if runout_key in pending:
        stats = book.runout.mean_stdev()
        tolerance = max(3.0 * stats.stdev, min_delta_g, 0.15 * stats.mean)
        band = score_level(raw_g, stats.mean, stats.stdev, **score_args)
        # A healthy known speed bin can have a different global mean.
        # For an unseen speed, demand a conservative global match instead.
        if hist.learned:
            bin_stats = hist.mean_stdev()
            bin_band = score_level(
                raw_g, bin_stats.mean, bin_stats.stdev, **score_args
            )
            consistent = (
                bin_band.kind is AnomalyKind.NONE
                and abs(raw_g - bin_stats.mean) <= max(
                    3.0 * bin_stats.stdev, min_delta_g, 0.15 * bin_stats.mean
                )
            )
        else:
            consistent = abs(raw_g - stats.mean) <= tolerance
        matches[runout_key] = consistent and band.kind is not AnomalyKind.LOW

    # Score HIGH and LOW on every eligible window, including validation.
    # Neither history may learn until all relevant references are trusted.
    trip = book.observe(
        raw_g, e_speed, edges, short_bead=False,
        confirm_windows=confirm_windows, recover_windows=recover_windows,
        trip_high=trip_high,
        allow_learn=admit_restored_window(allowed=allow_learn, pending_validation=bool(keys)),
        **score_args,
    )
    mismatch_trip = False
    for key in keys:
        if matches[key] and trip is None and all(matches.values()):
            pending[key] = max(0, pending[key]) + 1
            if pending[key] >= 3:
                del pending[key]
        elif not matches[key]:
            pending[key] = min(0, pending[key]) - 1
            if pending[key] <= -confirm_windows:
                mismatch_trip = True
        else:
            pending[key] = 0
    # Unclassifiable but persistent mismatch is a conservative JAM pause,
    # not permission to relearn. A real LOW takes its normal runout path.
    if trip is not None:
        return trip
    if mismatch_trip:
        return AnomalyKind.HIGH
    return None


