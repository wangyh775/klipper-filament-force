"""Existing on-demand force calibration and spike-check routines."""
# Copyright (C) 2026 Charlie Mayall
# GPL-3.0-or-later
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, cast
from .signal_core import deretract_has_spike


@dataclass
class SpikeCheck:
    """On-demand retract/deretract spike state (CHECK_SPIKE)."""

    active: bool = False
    tracking: bool = False
    force1: float = 0.0
    peak: float = 0.0
    n_samples: int = 0
    pending_detail: str = ""
    last_spike: int = 0
    last_delta_g: float = 0.0
    last_f1_g: float = 0.0
    last_peak_g: float = 0.0
    last_f2_g: float = 0.0
    last_n_samples: int = 0
    last_skip_reason: str = ""

    def abort(self) -> None:
        self.active = False
        self.tracking = False

    def note_force(self, force: float) -> None:
        if not self.tracking:
            return
        self.n_samples += 1
        if abs(force - self.force1) > abs(self.peak - self.force1):
            self.peak = force

    def begin(self, detail: str) -> None:
        self.active = True
        self.tracking = False
        self.pending_detail = detail
        self.n_samples = 0

    def on_f1(self, force: float) -> None:
        self.force1 = force
        self.peak = force
        self.tracking = True
        self.n_samples = 0

    def on_done(self, force2: float, spike_g: float) -> bool:
        self.tracking = False
        spike = deretract_has_spike(
            self.force1, self.peak, force2, spike_g=spike_g
        )
        delta = max(abs(self.peak - self.force1), abs(force2 - self.force1))
        self.last_spike = 1 if spike else 0
        self.last_delta_g = delta
        self.last_f1_g = self.force1
        self.last_peak_g = self.peak
        self.last_f2_g = force2
        self.last_n_samples = self.n_samples
        self.active = False
        self.pending_detail = ""
        return spike


@dataclass
class OhShitCal:
    """Cold-extrude jam peak for oh_shit_force."""

    active: bool = False
    tracking: bool = False
    margin: float = 0.5
    apply: bool = True
    ref: float = 0.0
    ref_sum: float = 0.0
    ref_n: int = 0
    peak_g: float = 0.0
    n_samples: int = 0
    last_peak_g: float = 0.0
    outcome: str = ""

    def abort(self) -> None:
        self.active = False
        self.tracking = False

    def begin(self, *, margin: float, apply: bool) -> None:
        self.active = True
        self.tracking = False
        self.margin = margin
        self.apply = apply
        self.ref = 0.0
        self.ref_sum = 0.0
        self.ref_n = 0
        self.peak_g = 0.0
        self.n_samples = 0
        self.outcome = ""

    def note(self, force: float) -> None:
        if not self.active:
            return
        if not self.tracking:
            self.ref_sum += force
            self.ref_n += 1
            return
        self.n_samples += 1
        raw = abs(force - self.ref)
        if raw > self.peak_g:
            self.peak_g = raw

    def start_extrude(self, fallback_force: float) -> None:
        if self.ref_n > 0:
            self.ref = self.ref_sum / self.ref_n
        else:
            self.ref = fallback_force
        self.peak_g = 0.0
        self.n_samples = 0
        self.tracking = True

    def finish(self) -> float:
        self.last_peak_g = self.peak_g
        self.active = False
        self.tracking = False
        return self.peak_g


def allow_cold_extrude(heater: object | None) -> Any:
    """Enable G1 E below min_extrude_temp. Returns a restore callback.

    CAL_OH_SHIT is a cold jam by design. Without this, G1 E dies with
    'Extrude below minimum temp' after TEMPERATURE_WAIT.
    """
    if heater is None:
        return lambda: None
    h = cast(Any, heater)
    setter = getattr(h, "set_cold_extrude", None)
    if setter is not None:
        prev = bool(getattr(h, "cold_extrude", False))
        setter(True, None)
        return lambda: setter(prev, None)
    # Upstream Klipper: can_extrude is derived from min_extrude_temp.
    prev_min = float(getattr(h, "min_extrude_temp", 0.0))
    h.min_extrude_temp = 0.0
    h.can_extrude = True

    def restore() -> None:
        h.min_extrude_temp = prev_min
        h.can_extrude = float(getattr(h, "smoothed_temp", 0.0)) >= prev_min

    return restore


