from filament_force.band_detection import AnomalyKind
from filament_force.continuous_diagnostic import ContinuousEvidence, run_native_extrusion, validate_extrusion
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
        assert len(d.windows) >= 3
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


def test_native_extrusion_validation() -> None:
    validate_extrusion(22., 3., 60., 21.)
    for args in ((0., 3., 60., 21.), (20., 3., 60., 21.),
                 (22., 3., 2., 21.), (22., 3., float("inf"), 21.)):
        with pytest.raises(ValueError):
            validate_extrusion(*args)


def test_native_single_g1_preserves_gcode_state() -> None:
    commands: list[str] = []
    run_native_extrusion(commands.append, lambda: True, 22., 3.)
    assert commands == [
        "SAVE_GCODE_STATE NAME=_FF_DIAG_STATE",
        "M83\nM220 S100\nM221 S100",
        "G1 E22.000000 F180.000000",
        "M400",
        "RESTORE_GCODE_STATE NAME=_FF_DIAG_STATE MOVE=0",
    ]


def test_native_error_drains_and_restores() -> None:
    commands: list[str] = []
    def run(command: str) -> None:
        commands.append(command)
        if command.startswith("G1 "):
            raise RuntimeError("move failed")
    with pytest.raises(RuntimeError, match="move failed"):
        run_native_extrusion(run, lambda: True, 22., 3.)
    assert commands[-2:] == ["M400", "RESTORE_GCODE_STATE NAME=_FF_DIAG_STATE MOVE=0"]


def test_native_context_loss_refuses_motion() -> None:
    commands: list[str] = []
    states = iter([True, False, False])
    with pytest.raises(RuntimeError, match="context changed"):
        run_native_extrusion(commands.append, lambda: next(states), 22., 3.)
    assert not any(c.startswith("G1 ") for c in commands)


def test_later_anomalous_window_revokes_provisional_health() -> None:
    d = evidence()
    feed(d, 1300.)
    assert d.result is Diagnosis.FLOW_COMPATIBLE
    feed(d, 2300., 200, 260)
    assert d.result is not Diagnosis.FLOW_COMPATIBLE


def test_force_trip_before_submission_refuses_g1_but_restores() -> None:
    commands: list[str] = []
    with pytest.raises(RuntimeError, match="context changed before G1"):
        run_native_extrusion(commands.append, lambda: True, 22., 3.,
                             submit_ready=lambda: False)
    assert not any(c.startswith("G1 ") for c in commands)
    assert commands[-2:] == ["M400", "RESTORE_GCODE_STATE NAME=_FF_DIAG_STATE MOVE=0"]


def test_buffered_pretransaction_samples_not_scored() -> None:
    d = evidence()
    d.start_print_time = 1.0
    d.note(Sample(.9, 4500.), -1.)
    assert d.result is Diagnosis.RUNNING
    assert d.last_timestamp is None
    assert d.extruded_mm == 0.


def test_force_protection_independent_of_missing_e_history() -> None:
    d = evidence()
    for i in range(25):
        d.note(Sample(i * .01, 4500.), float("nan"))
    assert d.result is Diagnosis.FORCE_LIMIT


def test_temperature_change_restores_state_but_refuses_recovery() -> None:
    commands: list[str] = []
    states = iter([True, True, False])
    with pytest.raises(RuntimeError, match="context changed after G1"):
        run_native_extrusion(commands.append, lambda: next(states), 22., 3.,
                             restore_ready=lambda: True)
    assert commands[-2:] == ["M400", "RESTORE_GCODE_STATE NAME=_FF_DIAG_STATE MOVE=0"]


def test_new_job_does_not_restore_old_gcode_state() -> None:
    commands: list[str] = []
    with pytest.raises(RuntimeError, match="state ownership lost"):
        run_native_extrusion(commands.append, lambda: True, 22., 3.,
                             restore_ready=lambda: False)
    assert commands[-1] == "M400"
    assert not any(c.startswith("RESTORE_GCODE_STATE") for c in commands)
