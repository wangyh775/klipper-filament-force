from filament_force.band_detection import AnomalyKind
from filament_force.continuous_diagnostic import ContinuousEvidence, MotionRequest
from filament_force.detection_pipeline import ToolForceBook
from filament_force.free_air import Diagnosis
from filament_force.signal_core import Sample, EWindowAccumulator
from filament_force.strategies import (DetectorSession, SpeedBinModelSource,
    AbsoluteForceConfig, AbsoluteForceStrategy, StatisticalConfig, StatisticalForceStrategy)
import pytest


def evidence() -> ContinuousEvidence:
    book = ToolForceBook(2, 16, 5)
    for _ in range(5):
        book.bins[1].append(1000.)
        book.runout.append(1000.)
    model = SpeedBinModelSource(book, (1.,), {}, -1)
    session = DetectorSession(300., EWindowAccumulator(1., .05),
        AbsoluteForceStrategy(AbsoluteForceConfig(4000., .15, .05)),
        StatisticalForceStrategy(model, StatisticalConfig(), allow_learning=False),
        -1, 5, .05, .1, 3)
    return ContinuousEvidence(session, 2., 0., 30.)


def feed(d: ContinuousEvidence, force: float, start: int = 0, end: int = 200) -> None:
    for i in range(start, end):
        t = i / 100.
        d.note(Sample(t, force), t * 2.)


@pytest.mark.parametrize("force,result", [(1300., Diagnosis.FLOW_COMPATIBLE),
    (2300., Diagnosis.RESTRICTION_SUSPECTED), (320., Diagnosis.LOW_FORCE),
    (4500., Diagnosis.FORCE_LIMIT)])
def test_continuous_evidence_uses_shared_tare_and_strategies(force: float, result: Diagnosis) -> None:
    d = evidence()
    feed(d, force)
    assert d.result is result
    if result is not Diagnosis.FORCE_LIMIT:
        assert len(d.windows) == 3
        assert all(w.mean_g == pytest.approx(abs(force - 300.)) for w in d.windows)


def test_hard_limit_overrides_provisional_health_during_drain() -> None:
    d = evidence()
    feed(d, 1300.)
    assert d.result is Diagnosis.FLOW_COMPATIBLE
    feed(d, 4500., 200, 230)
    assert d.result is Diagnosis.FORCE_LIMIT


def test_sample_gap_or_reverse_never_authorizes_recovery() -> None:
    d = evidence()
    feed(d, 1300., 0, 20)
    d.note(Sample(.5, 1300.), 1.)
    assert d.result is Diagnosis.INCONCLUSIVE
    d = evidence()
    feed(d, 1300., 0, 20)
    d.note(Sample(.2, 1300.), 0.)
    assert d.result is Diagnosis.INCONCLUSIVE


def test_motion_request_rejects_unbounded_or_inconsistent_limits() -> None:
    with pytest.raises(ValueError):
        MotionRequest(2., 30., 60., 31.)
    with pytest.raises(ValueError):
        MotionRequest(2., 30., float("inf"), .5)
