"""Job-scoped software tare; never changes load-cell calibration."""
from dataclasses import dataclass, field
from math import isfinite
from statistics import fmean

from .signal_core import Sample

TARE_STRATEGY_VERSION = 1


@dataclass
class TareCapture:
    start: float
    end: float
    max_span_g: float
    max_gap_s: float
    samples: list[Sample] = field(default_factory=list)
    invalid: bool = False

    def note(self, sample: Sample) -> None:
        if not self.start <= sample.timestamp <= self.end:
            return
        if not isfinite(sample.force) or len(self.samples) >= 20000:
            self.invalid = True
            return
        if self.samples and not 0 < sample.timestamp - self.samples[-1].timestamp <= self.max_gap_s + 1e-9:
            self.invalid = True
        self.samples.append(sample)

    def finish(self) -> float | None:
        if self.invalid or len(self.samples) < 5:
            return None
        if (self.samples[0].timestamp - self.start > self.max_gap_s + 1e-9
                or self.end - self.samples[-1].timestamp > self.max_gap_s + 1e-9):
            return None
        values = [s.force for s in self.samples]
        if max(values) - min(values) > self.max_span_g:
            return None
        return fmean(values)
