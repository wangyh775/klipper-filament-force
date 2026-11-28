"""
# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.
"""

"""Pure signal processing and window aggregation.

Historical model/detector names are re-exported for compatibility.
New code should import from force_model or detection_policy directly.
"""
from __future__ import annotations

import math
import statistics
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Deque, NamedTuple, cast

from .force_model import (
    DEFAULT_SPEED_BIN_EDGES as DEFAULT_SPEED_BIN_EDGES,
    MeanStdev as MeanStdev,
    normalise_speed_bin_edges as normalise_speed_bin_edges,
    speed_bin_count as speed_bin_count,
    speed_bin_index as speed_bin_index,
    expected_force_stats as expected_force_stats,
)
from .detection_policy import (
    AnomalyKind as AnomalyKind,
    TripKind as TripKind,
    BandResult as BandResult,
    score_level as score_level,
    ToolForceHistory as ToolForceHistory,
    ToolForceBook as ToolForceBook,
    observe_restored as observe_restored,
)

class Sample(NamedTuple):
    """One load-cell force reading."""

    timestamp: float
    force: float

    @classmethod
    def from_raw(cls, row: object) -> Sample | None:
        try:
            cells = cast(Sequence[Any], row)
            timestamp, force = float(cells[0]), float(cells[1])
            if not math.isfinite(timestamp) or not math.isfinite(force):
                return None
            return cls(timestamp, force)
        except (TypeError, ValueError, IndexError, KeyError, OverflowError):
            return None


def iter_load_cell_samples(msg: object) -> list[Sample]:
    """Parse a Kalico LoadCell.add_client payload into Samples.

    Wire format: ``{"data": [[time, force_g, ...], ...], ...}``. Extra
    columns after force are ignored.
    """
    if not isinstance(msg, dict):
        return []
    raw = msg.get("data")
    if not isinstance(raw, list):
        return []
    out: list[Sample] = []
    for row in raw:
        parsed = Sample.from_raw(row)
        if parsed is not None:
            out.append(parsed)
    return out


def is_short_bead(
    t_win: float, *, after_idle: bool, min_learn_s: float
) -> bool:
    """True when a window after an idle gap is too short to learn.

    Continuous extrusion is never a short bead, even if ``t_win`` is
    below ``min_learn_s`` (4 mm at cruise often is).
    """
    return after_idle and t_win < min_learn_s


def force_ref_from_idle_samples(n: int, total: float) -> float | None:
    """Tare from E-idle samples. None means keep waiting.

    Must not be faked as 0.0: the cell sits around -2kg, and |F-0| is
    scored as a jam against a learned ~400g band.
    """
    if n <= 0:
        return None
    return total / n


def rolling_mean(samples: Sequence[Sample], t: float, window_s: float) -> float | None:
    """Mean of force samples with timestamp in [t - window_s, t]."""
    t_start = t - window_s
    vals = [s.force for s in samples if s.timestamp >= t_start]
    if not vals:
        return None
    return statistics.fmean(vals)


def gate_unretract(de: float, unretract_remaining: float) -> tuple[float, float, bool]:
    """Split extruder delta into scoreable forward E vs unretract.

    Retracts (``de < 0``) add to ``unretract_remaining``. The next matching
    forward millimetres are treated as de-retract/prime and are not scored.
    Returns ``(forward_de, new_remaining, reset_window)`` where
    ``reset_window`` is True on retract so a forward-E window does not span
    a retract/prime cycle.
    """
    if de < 0.0:
        return 0.0, unretract_remaining - de, True
    if de == 0.0:
        return 0.0, unretract_remaining, False
    if unretract_remaining <= 0.0:
        return de, 0.0, False
    skip = min(de, unretract_remaining)
    return de - skip, unretract_remaining - skip, False


def deretract_has_spike(
    force1_g: float,
    peak_force_g: float,
    force2_g: float,
    *,
    spike_g: float,
) -> bool:
    """True if deretract produced a force spike vs post-retract Force1.

    Uses the larger of peak-during-deretract and final Force2 excursion
    from Force1 (absolute grams).
    """
    peak_delta = abs(peak_force_g - force1_g)
    end_delta = abs(force2_g - force1_g)
    return max(peak_delta, end_delta) >= max(0.0, spike_g)


def oh_shit_from_jam_peak(
    peak_g: float,
    current_g: float,
    *,
    margin: float = 0.5,
) -> float | None:
    """Suggested oh_shit_force from a cold-jam peak, or None if not usable.

    ``margin`` is a fraction of peak so the trip sits below a hard jam and
    above print force. None if the peak (or the suggested value) does not
    beat ``current_g`` - applying that would lower the trip.
    """
    if not 0.0 < margin <= 1.0:
        raise ValueError("margin must be in (0, 1]")
    if peak_g <= 0.0:
        return None
    suggested = peak_g * margin
    if peak_g <= current_g or suggested <= current_g:
        return None
    return suggested


def forward_e_for_test_runout(
    retract_mm: float, detection_length: float, confirm_windows: int
) -> float:
    """Forward E mm for FILAMENT_FORCE_TEST_RUNOUT after a retract.

    Extra ``retract_mm`` covers unretract skip. ``detection_length *
    (confirm_windows + 1)`` is one window more than the trip streak.
    """
    return retract_mm + detection_length * (confirm_windows + 1)


class WindowLevel(NamedTuple):
    """Completed forward-E window score.

    ``level`` is raw grams (mean |F-ref|). ``e_speed`` selects the learn
    bin and the HIGH band.
    """

    level: float
    e_speed: float
    t_win: float = 0.0
    sample_count: int = 0
    max_sample_gap_s: float = 0.0
    sample_span_s: float = 0.0

    def qualified(self, *, min_samples: int, max_gap_s: float,
                  edge_allowance_s: float) -> bool:
        return (self.sample_count >= min_samples
                and self.max_sample_gap_s <= max_gap_s
                and self.sample_span_s + edge_allowance_s >= self.t_win)


@dataclass
class EWindowAccumulator:
    """Forward-E window spanning many tiny print moves.

    Accumulates commanded forward E until ``detection_length`` mm across G1
    boundaries. Raw force is **mean |rolling_mean(force) - ref|** over
    samples in that window. ``ref`` is locked at arm / window start (tare
    or seat preload) and must not be refreshed mid-print.

    Travel idle longer than ``idle_reset_s`` (applied by the caller via
    ``note_idle``) clears a partial window so beads do not stitch.
    ``min_learn_s`` applies only to the first window after that idle.
    """

    detection_length: float
    rolling_window_s: float
    e_accum: float = 0.0
    force_ref: float = 0.0
    level_sum: float = 0.0
    level_n: int = 0
    e_speed_sum: float = 0.0
    e_speed_weight: float = 0.0
    first_e_time: float | None = None
    last_e_time: float | None = None
    samples: Deque[Sample] = field(default_factory=deque)
    active: bool = False
    first_sample_time: float | None = None
    last_sample_time: float | None = None
    max_sample_gap_s: float = 0.0

    def reset(self) -> None:
        self.first_sample_time = self.last_sample_time = None
        self.max_sample_gap_s = 0.0
        self.e_accum = 0.0
        self.level_sum = 0.0
        self.level_n = 0
        self.e_speed_sum = 0.0
        self.e_speed_weight = 0.0
        self.first_e_time = None
        self.last_e_time = None
        self.samples.clear()
        self.active = False

    @property
    def mean_level(self) -> float:
        if self.level_n <= 0:
            return 0.0
        return self.level_sum / self.level_n

    @property
    def mean_e_speed(self) -> float:
        if self.e_speed_weight <= 0.0:
            return 0.0
        return self.e_speed_sum / self.e_speed_weight

    @property
    def t_win(self) -> float:
        if self.first_e_time is None or self.last_e_time is None:
            return 0.0
        return max(0.0, self.last_e_time - self.first_e_time)

    def start(self, force_ref: float = 0.0) -> None:
        self.reset()
        self.force_ref = force_ref
        self.active = True

    def note_idle(self, idle_s: float, idle_reset_s: float) -> bool:
        """Reset a partial window after a travel/idle gap.

        Returns True if a non-empty window was discarded.
        """
        if idle_s <= idle_reset_s:
            return False
        if not self.active and self.e_accum <= 0.0 and self.level_n <= 0:
            return False
        self.reset()
        return True

    def add_force(self, sample: Sample) -> None:
        if not self.active:
            return
        if self.first_sample_time is None:
            self.first_sample_time = sample.timestamp
        if self.last_sample_time is not None:
            gap = sample.timestamp - self.last_sample_time
            if gap <= 0:
                self.max_sample_gap_s = float("inf")
            else:
                self.max_sample_gap_s = max(self.max_sample_gap_s, gap)
        self.last_sample_time = sample.timestamp
        self.samples.append(sample)
        keep = self.rolling_window_s + 0.5
        cutoff = sample.timestamp - keep
        while self.samples and self.samples[0].timestamp < cutoff:
            self.samples.popleft()
        rm = rolling_mean(self.samples, sample.timestamp, self.rolling_window_s)
        if rm is None:
            return
        self.level_sum += abs(rm - self.force_ref)
        self.level_n += 1

    def add_forward_e(
        self,
        de: float,
        force_ref: float | None = None,
        *,
        e_speed: float | None = None,
        eventtime: float | None = None,
    ) -> WindowLevel | None:
        """Add forward E mm. Returns a WindowLevel when the window completes.

        ``e_speed`` is commanded forward E speed (mm/s) for this segment
        (bin selection). ``eventtime`` tracks wall-time span for
        the short-bead gate.

        Returns None when the window completes with no force samples (avoid
        scoring a bogus 0 as runout).
        """
        if de <= 0:
            return None
        if not self.active:
            self.start(0.0 if force_ref is None else force_ref)
        if eventtime is not None:
            if self.first_e_time is None:
                self.first_e_time = eventtime
            self.last_e_time = eventtime
        self.e_accum += de
        if e_speed is not None and e_speed > 0.0:
            self.e_speed_sum += e_speed * de
            self.e_speed_weight += de
        if self.e_accum < self.detection_length:
            return None
        if self.level_n <= 0:
            self.reset()
            return None
        raw = self.mean_level
        mean_spd = self.mean_e_speed
        span = self.t_win
        count, gap = self.level_n, self.max_sample_gap_s
        first, last = self.first_sample_time, self.last_sample_time
        sample_span = max(0.0, last - first) if first is not None and last is not None else 0.0
        self.reset()
        return WindowLevel(
            level=raw, e_speed=mean_spd, t_win=span,
            sample_count=count, max_sample_gap_s=gap, sample_span_s=sample_span,
        )
