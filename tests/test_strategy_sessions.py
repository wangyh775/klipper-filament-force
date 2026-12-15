import pytest

from filament_force.band_detection import AnomalyKind
from filament_force.context import OperatingContext
from filament_force.detection_pipeline import ToolForceBook, observe_restored
from filament_force.signal_core import Sample, EWindowAccumulator, WindowLevel
from filament_force.strategies import (
    AbsoluteForceConfig, AbsoluteForceStrategy, StatisticalConfig,
    StatisticalForceStrategy, SpeedBinModelSource, DetectorSession, builtin_registry,
)


def source() -> SpeedBinModelSource:
    book = ToolForceBook(2, 16, 5)
    for value in [1000., 1010., 990., 1000., 1000.]:
        book.bins[1].append(value)
        book.runout.append(value)
    return SpeedBinModelSource(book, (1.,), {}, -1)


def context(t: float, speed: float = 2.) -> OperatingContext:
    return OperatingContext(tool=-1, eventtime=t, extrusion_speed=speed, short_bead=False)


def test_shared_model_frozen_diagnostic_independent_confirmation() -> None:
    model = source()
    primary = StatisticalForceStrategy(model, StatisticalConfig())
    diagnostic = StatisticalForceStrategy(model, StatisticalConfig(), allow_learning=False)
    before = model.snapshot()
    for t in (1., 2.):
        assert primary.observe_window(2000., context(t)).trip is None
    assert model.book.jam_streak == 2
    assert diagnostic.observe_window(2000., context(3.)).trip is None
    assert diagnostic.observe_window(2000., context(4.)).trip is None
    assert diagnostic.observe_window(2000., context(5.)).trip is AnomalyKind.HIGH
    assert model.book.jam_streak == 2 and model.snapshot() == before
    for t in (6., 7., 8.):
        assert diagnostic.observe_window(1100., context(t)).healthy
    assert model.snapshot() == before


def test_pending_or_unlearned_reference_cannot_authorize_health() -> None:
    model = source()
    model.pending[(-1, 1)] = 0
    diagnostic = StatisticalForceStrategy(model, StatisticalConfig(), allow_learning=False)
    for t in range(5):
        assert not diagnostic.observe_window(1000., context(float(t))).trusted
    assert model.pending == {(-1, 1): 0}
    model.pending.clear()
    fresh = StatisticalForceStrategy(model, StatisticalConfig(), allow_learning=False)
    assert not fresh.observe_window(1000., context(1., .5)).healthy


def test_primary_preserves_legacy_observation_order_and_learning() -> None:
    a, b = source(), source()
    s = StatisticalForceStrategy(a, StatisticalConfig())
    for t, value in enumerate([1020., 980., 2000., 2000., 2000., 40., 40., 40., 1000.]):
        result = s.observe_window(value, context(float(t)))
        expected = observe_restored(b.book, b.pending, -1, value, 2., b.edges,
            short_bead=False, high_sigma=4., min_delta_g=15., confirm_windows=3,
            recover_windows=2, drop_ratio=.35, runout_max_level_g=80.,
            trip_high=True, eventtime=float(t))
        assert result.trip is expected
        assert a.snapshot() == b.snapshot()
        assert a.book.jam_streak == b.book.jam_streak
        assert a.book.runout.anomalous_streak == b.book.runout.anomalous_streak


def test_absolute_strategy_state_and_gap_are_independent() -> None:
    registry = builtin_registry()
    a = registry.samples["absolute_force"](AbsoluteForceConfig(4000., .15, .1))
    b = registry.samples["absolute_force"](AbsoluteForceConfig(4000., .15, .1))
    assert not a.observe_sample(Sample(0., 4100.), reference=0., eligible=True)
    assert not a.observe_sample(Sample(.08, 4100.), reference=0., eligible=True)
    assert not b.observe_sample(Sample(.16, 4100.), reference=0., eligible=True)
    assert a.observe_sample(Sample(.16, 4100.), reference=0., eligible=True)
    assert not b.observe_sample(Sample(.4, 4100.), reference=0., eligible=True)


def test_detector_health_requires_consecutive_qualified_windows() -> None:
    model = source()
    d = DetectorSession(0., EWindowAccumulator(7., .05),
        AbsoluteForceStrategy(AbsoluteForceConfig(4000., .15)),
        StatisticalForceStrategy(model, StatisticalConfig(), allow_learning=False),
        -1, 5, .05, 1., 3)
    good = WindowLevel(1000., 2., 3., 100, .01, 3.)
    bad = WindowLevel(1000., 2., 3., 2, .5, .5)
    for t in (1., 2.):
        assert d.score_window(good, t).healthy
    assert not d.compatible
    assert not d.score_window(bad, 3.).healthy
    for t in (4., 5., 6.):
        assert d.score_window(good, t).healthy
    assert d.compatible
    d.reset()
    assert not d.compatible


def test_runtime_factory_instances_and_model_adapter() -> None:
    from filament_force.strategies import make_absolute, make_statistical, make_speed_bin_source
    model = source()
    adapter = make_speed_bin_source(model.book, model.edges, model.pending, model.tool)
    assert adapter.book is model.book
    a = make_absolute(AbsoluteForceConfig(4000., .15))
    b = make_absolute(AbsoluteForceConfig(4000., .15))
    assert a is not b
    primary = make_statistical(adapter, StatisticalConfig(), allow_learning=True)
    diagnostic = make_statistical(adapter, StatisticalConfig(), allow_learning=False)
    assert primary is not diagnostic


def test_conservative_multi_strategy_fusion() -> None:
    from unittest.mock import Mock
    from filament_force.strategies import WindowDecision, WindowStrategyGroup
    healthy = Mock()
    healthy.observe_window.return_value = WindowDecision(None, AnomalyKind.NONE, True, True)
    unknown = Mock()
    unknown.observe_window.return_value = WindowDecision()
    group = WindowStrategyGroup((healthy, unknown))
    assert not group.observe_window(1000., context(1.)).healthy
    unknown.observe_window.return_value = WindowDecision(AnomalyKind.LOW, AnomalyKind.LOW, False, True)
    assert group.observe_window(1000., context(2.)).trip is AnomalyKind.LOW
    healthy.observe_window.return_value = WindowDecision(AnomalyKind.HIGH, AnomalyKind.HIGH, False, True)
    assert group.observe_window(1000., context(3.)).trip is AnomalyKind.HIGH
    group.reset()
    healthy.reset.assert_called_once()
    unknown.reset.assert_called_once()


@pytest.mark.parametrize("learn", [False, True])
@pytest.mark.parametrize("high", [False, True])
@pytest.mark.parametrize("low", [False, True])
def test_independent_force_switches(learn, high, low):
    config = StatisticalConfig(model_learning=learn, trip_high=high, trip_low=low)
    for value, enabled, kind in ((2000., high, AnomalyKind.HIGH),
                                 (10., low, AnomalyKind.LOW)):
        model = source()
        strategy = StatisticalForceStrategy(model, config)
        strategy.observe_window(1000., context(1.))
        assert len(model.book.bins[1].windows) == 5 + int(learn)
        assert len(model.book.runout.windows) == 5 + int(learn)
        before = model.snapshot()
        for t in (2., 3.):
            assert strategy.observe_window(value, context(t)).trip is None
        decision = strategy.observe_window(value, context(4.))
        assert decision.trip is (kind if enabled else None)
        assert not decision.healthy
        assert model.snapshot() == before
