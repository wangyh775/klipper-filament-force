"""Detector strategy contracts and built-ins, without printer or motion IO.

The legacy primary book is the sole writable statistics owner. Diagnostic
sessions consume a frozen view of that book and cannot train or validate it.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Protocol, Callable

from .band_detection import AnomalyKind
from .context import OperatingContext
from .detection_pipeline import ToolForceBook, observe_restored
from .force_model import MeanStdev, speed_bin_index
from .protection import hard_force_transition
from .signal_core import Sample, EWindowAccumulator, WindowLevel


@dataclass(frozen=True)
class AbsoluteForceConfig:
    force_limit: float
    dwell_s: float
    max_gap_s: float = .05

    def __post_init__(self) -> None:
        if not all(isfinite(x) and x > 0 for x in
                   (self.force_limit, self.dwell_s, self.max_gap_s)):
            raise ValueError("invalid absolute force parameters")


class SampleStrategy(Protocol):
    def reset(self) -> None: ...
    def observe_sample(self, sample: Sample, *, reference: float,
                       eligible: bool) -> bool: ...


@dataclass
class AbsoluteForceStrategy:
    config: AbsoluteForceConfig
    above_since: float | None = None
    last_timestamp: float | None = None

    def reset(self) -> None:
        self.above_since = self.last_timestamp = None

    def observe_sample(self, sample: Sample, *, reference: float,
                       eligible: bool) -> bool:
        if not all(isfinite(x) for x in (sample.timestamp, sample.force, reference)):
            self.reset()
            return False
        if self.last_timestamp is not None:
            gap = sample.timestamp - self.last_timestamp
            if gap <= 0:
                self.reset()
                return False
            if gap > self.config.max_gap_s:
                self.above_since = None
        self.last_timestamp = sample.timestamp
        self.above_since, due = hard_force_transition(
            self.above_since, sample.timestamp, eligible=eligible,
            force_g=abs(sample.force-reference), limit_g=self.config.force_limit,
            dwell_s=self.config.dwell_s)
        return due


@dataclass(frozen=True)
class StatisticalConfig:
    high_sigma: float = 4.0
    min_delta_g: float = 15.0
    confirm_windows: int = 3
    recover_windows: int = 2
    drop_ratio: float = .35
    runout_max_level_g: float = 80.0
    trip_high: bool = True
    max_gap_s: float = 30.0
    trip_low: bool = True
    model_learning: bool = True


@dataclass(frozen=True)
class ModelSnapshot:
    """Detached evidence from one shared model, not a second trained model."""
    bins: tuple[tuple[float, ...], ...]
    runout: tuple[float, ...]
    edges: tuple[float, ...]
    history_n: int
    min_learn_windows: int
    pending: frozenset[int]

    def trusted(self, speed: float) -> bool:
        if not isfinite(speed) or speed <= 0:
            return False
        i = speed_bin_index(speed, self.edges)
        return (i not in self.pending and -1 not in self.pending
                and len(self.bins[i]) >= self.min_learn_windows
                and len(self.runout) >= self.min_learn_windows)


class ForceModelSource(Protocol):
    """Read-only model access contract; future sources can implement it."""
    def reference(self, speed: float) -> MeanStdev | None: ...
    def global_reference(self) -> MeanStdev | None: ...
    def snapshot(self) -> ModelSnapshot: ...


@dataclass
class SpeedBinModelSource:
    book: ToolForceBook
    edges: tuple[float, ...]
    pending: dict[tuple[int, int], int]
    tool: int

    def reference(self, speed: float) -> MeanStdev | None:
        index = speed_bin_index(speed, self.edges)
        hist = self.book.bin_hist(index)
        if not hist.learned or (self.tool, index) in self.pending:
            return None
        return hist.mean_stdev()

    def global_reference(self) -> MeanStdev | None:
        if not self.book.runout.learned or (self.tool, -1) in self.pending:
            return None
        return self.book.runout.mean_stdev()

    def snapshot(self) -> ModelSnapshot:
        return ModelSnapshot(
            tuple(tuple(hist.windows) for hist in self.book.bins),
            tuple(self.book.runout.windows), self.edges,
            self.book.history_n, self.book.min_learn_windows,
            frozenset(index for tool, index in self.pending if tool == self.tool))


@dataclass(frozen=True)
class WindowDecision:
    trip: AnomalyKind | None = None
    kind: AnomalyKind | None = None
    healthy: bool = False
    trusted: bool = False
    expected_g: float | None = None


class WindowStrategy(Protocol):
    def reset(self) -> None: ...
    def observe_window(self, level: float, context: OperatingContext) -> WindowDecision: ...


class ConfiguredWindowStrategy(WindowStrategy, Protocol):
    source: SpeedBinModelSource
    config: StatisticalConfig


class StatisticalForceStrategy:
    """Use the existing score/admission/confirmation pipeline in both modes.

    Primary mode retains the original writable book and restored-model
    validation. A diagnostic session uses detached histories, independent
    confirmation, and a frozen trust mask; learning is always disabled.
    """
    def __init__(self, source: SpeedBinModelSource, config: StatisticalConfig,
                 *, allow_learning: bool = True) -> None:
        self.config = config
        self.source = source
        self._snapshot: ModelSnapshot | None = None
        self._learning = allow_learning
        if allow_learning:
            self._book = source.book
            self._pending = source.pending
            self._edges = source.edges
        else:
            frozen = source.snapshot()
            self._snapshot = frozen
            self._edges = frozen.edges
            self._book = ToolForceBook(len(frozen.bins), frozen.history_n,
                                       frozen.min_learn_windows)
            for hist, values in zip(self._book.bins, frozen.bins):
                for value in values:
                    hist.append(value)
            for value in frozen.runout:
                self._book.runout.append(value)
            # Pending validation may only be advanced by primary printing.
            self._pending = {}

    def reset(self) -> None:
        self._book.clear_streaks()

    def observe_window(self, level: float, context: OperatingContext) -> WindowDecision:
        if context.tool != self.source.tool:
            self.reset()
            return WindowDecision()
        c = self.config
        if self._snapshot is not None and not self._snapshot.trusted(context.extrusion_speed):
            self.reset()
            return WindowDecision()
        trip = observe_restored(
            self._book, {} if context.ignore_jam else self._pending, context.tool,
            level, context.extrusion_speed, self._edges,
            short_bead=context.short_bead, high_sigma=c.high_sigma,
            min_delta_g=c.min_delta_g, confirm_windows=c.confirm_windows,
            recover_windows=c.recover_windows, drop_ratio=c.drop_ratio,
            runout_max_level_g=c.runout_max_level_g, trip_high=c.trip_high and not context.ignore_jam,
            trip_low=c.trip_low,
            eventtime=context.eventtime, max_gap_s=c.max_gap_s,
            allow_learn=(self._learning and c.model_learning and context.learning_allowed
                         and not context.ignore_jam))
        if context.short_bead or not isfinite(level) or not isfinite(context.extrusion_speed):
            if self._snapshot is not None:
                self.reset()
            return WindowDecision(trip=trip)
        index = speed_bin_index(context.extrusion_speed, self._edges)
        band = self._book.last_high_band
        trusted = (band is not None and self._book.runout.learned
                   and (context.tool, index) not in self._pending
                   and (context.tool, -1) not in self._pending)
        if not trusted or band is None:
            return WindowDecision(trip=trip)
        # Global HIGH is not jam evidence. Bin LOW is not healthy evidence.
        kind = (AnomalyKind.HIGH if band.kind is AnomalyKind.HIGH else
                AnomalyKind.LOW if self._book.runout.last_kind is AnomalyKind.LOW
                or band.kind is AnomalyKind.LOW else AnomalyKind.NONE)
        return WindowDecision(trip, kind, trip is None and kind is AnomalyKind.NONE, True, band.mean)


class StrategyRegistry:
    """Separate registries preserve sample/window type contracts."""
    def __init__(self) -> None:
        self.samples: dict[str, Callable[[AbsoluteForceConfig], SampleStrategy]] = {}
        self.windows: dict[str, Callable[[SpeedBinModelSource, StatisticalConfig, bool], ConfiguredWindowStrategy]] = {}

    def register_sample(self, name: str, factory: Callable[[AbsoluteForceConfig], SampleStrategy]) -> None:
        if name in self.samples:
            raise ValueError(f"duplicate sample strategy: {name}")
        self.samples[name] = factory

    def register_window(self, name: str, factory: Callable[[SpeedBinModelSource, StatisticalConfig, bool], ConfiguredWindowStrategy]) -> None:
        if name in self.windows:
            raise ValueError(f"duplicate window strategy: {name}")
        self.windows[name] = factory


class ModelRegistry:
    """Factory registry for read-only access adapters over the authoritative model.

    New persistent model schemas must implement their own lifecycle; they
    must not silently reuse the speed-bin JSON format.
    """
    def __init__(self) -> None:
        self.factories: dict[str, Callable[[ToolForceBook, tuple[float, ...],
                                          dict[tuple[int, int], int], int], ForceModelSource]] = {}

    def register(self, name: str, factory: Callable[[ToolForceBook, tuple[float, ...],
                  dict[tuple[int, int], int], int], ForceModelSource]) -> None:
        if name in self.factories:
            raise ValueError(f"duplicate model source: {name}")
        self.factories[name] = factory


def builtin_models() -> ModelRegistry:
    registry = ModelRegistry()
    registry.register("speed_bin", SpeedBinModelSource)
    return registry


def builtin_registry() -> StrategyRegistry:
    registry = StrategyRegistry()
    registry.register_sample("absolute_force", AbsoluteForceStrategy)
    registry.register_window("statistical_force", lambda source, config, learn:
                             StatisticalForceStrategy(source, config, allow_learning=learn))
    return registry


# Shared factories, independent state for each call. No automatic import of
# third-party code from printer.cfg.
RUNTIME_STRATEGIES = builtin_registry()
RUNTIME_MODELS = builtin_models()


def make_absolute(config: AbsoluteForceConfig) -> AbsoluteForceStrategy:
    strategy = RUNTIME_STRATEGIES.samples["absolute_force"](config)
    if not isinstance(strategy, AbsoluteForceStrategy):
        raise TypeError("mandatory absolute force strategy must preserve protection contract")
    return strategy


def make_speed_bin_source(book: ToolForceBook, edges: tuple[float, ...],
                          pending: dict[tuple[int, int], int], tool: int) -> SpeedBinModelSource:
    source = RUNTIME_MODELS.factories["speed_bin"](book, edges, pending, tool)
    if not isinstance(source, SpeedBinModelSource):
        raise TypeError("legacy learning requires a speed-bin source")
    return source


def make_statistical(source: SpeedBinModelSource, config: StatisticalConfig,
                     *, allow_learning: bool,
                     name: str = "statistical_force") -> ConfiguredWindowStrategy:
    return RUNTIME_STRATEGIES.windows[name](source, config, allow_learning)


class WindowStrategyGroup:
    """Conservative result fusion for independent window strategy objects.

    Any confirmed anomaly wins (HIGH takes precedence over LOW); health
    requires all participating strategies to provide trusted healthy results.
    This group owns no model and cannot itself admit training data.
    """
    def __init__(self, strategies: tuple[WindowStrategy, ...]) -> None:
        if not strategies:
            raise ValueError("empty window strategy group")
        self.strategies = strategies

    def reset(self) -> None:
        for strategy in self.strategies:
            strategy.reset()

    def observe_window(self, level: float, context: OperatingContext) -> WindowDecision:
        results = [s.observe_window(level, context) for s in self.strategies]
        trip = (AnomalyKind.HIGH if any(r.trip is AnomalyKind.HIGH for r in results)
                else AnomalyKind.LOW if any(r.trip is AnomalyKind.LOW for r in results) else None)
        kind = (AnomalyKind.HIGH if any(r.kind is AnomalyKind.HIGH for r in results)
                else AnomalyKind.LOW if any(r.kind is AnomalyKind.LOW for r in results)
                else AnomalyKind.NONE if all(r.kind is AnomalyKind.NONE for r in results) else None)
        trusted = all(r.trusted for r in results)
        return WindowDecision(trip, kind, trip is None and trusted
                              and all(r.healthy for r in results), trusted)


@dataclass
class DetectorSession:
    """Independent signal and strategy calculators; no motion execution."""
    reference: float
    accumulator: EWindowAccumulator
    protection: SampleStrategy
    statistical: WindowStrategy
    tool: int
    min_samples: int
    max_sample_gap_s: float
    edge_allowance_s: float
    healthy_windows: int
    healthy_streak: int = 0
    last_window_time: float | None = None
    max_window_gap_s: float = 30.0

    def reset(self) -> None:
        self.accumulator.reset()
        self.protection.reset()
        self.statistical.reset()
        self.healthy_streak = 0
        self.last_window_time = None

    def note_sample(self, sample: Sample, *, moving: bool = True) -> bool:
        if moving:
            self.accumulator.add_force(sample)
        return self.protection.observe_sample(sample, reference=self.reference, eligible=True)

    def note_forward_e(self, distance: float, speed: float, eventtime: float) -> WindowLevel | None:
        return self.accumulator.add_forward_e(distance, self.reference,
                                              e_speed=speed, eventtime=eventtime)

    def score_window(self, window: WindowLevel, eventtime: float) -> WindowDecision:
        if not window.qualified(min_samples=self.min_samples,
                                max_gap_s=self.max_sample_gap_s,
                                edge_allowance_s=self.edge_allowance_s):
            self.statistical.reset()
            self.healthy_streak = 0
            self.last_window_time = None
            return WindowDecision()
        if (self.last_window_time is not None
                and not 0 <= eventtime - self.last_window_time <= self.max_window_gap_s):
            self.statistical.reset()
            self.healthy_streak = 0
        self.last_window_time = eventtime
        result = self.statistical.observe_window(
            window.level, OperatingContext(tool=self.tool, eventtime=eventtime,
                                            extrusion_speed=window.e_speed, short_bead=False))
        self.healthy_streak = self.healthy_streak + 1 if result.healthy else 0
        return result

    @property
    def compatible(self) -> bool:
        return self.healthy_streak >= self.healthy_windows
