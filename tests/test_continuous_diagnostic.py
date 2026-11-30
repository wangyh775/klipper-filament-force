from filament_force.band_detection import AnomalyKind
from filament_force.continuous_diagnostic import ContinuousEvidence, run_native_extrusion, validate_extrusion
from filament_force.detection_pipeline import ToolForceBook
from filament_force.free_air import Diagnosis
from filament_force.signal_core import Sample, EWindowAccumulator
from filament_force.strategies import (DetectorSession, SpeedBinModelSource,
    AbsoluteForceConfig, AbsoluteForceStrategy, StatisticalConfig, StatisticalForceStrategy)
import pytest


def evidence(window_mm: float = 1., distance: float = 30.) -> ContinuousEvidence:
    book = ToolForceBook(2, 16, 5)
    for _ in range(5):
        book.bins[1].append(1000.)
        book.runout.append(1000.)
    model = SpeedBinModelSource(book, (1.,), {}, -1)
    session = DetectorSession(300., EWindowAccumulator(window_mm, .05),
        AbsoluteForceStrategy(AbsoluteForceConfig(4000., .15, .05)),
        StatisticalForceStrategy(model, StatisticalConfig(), allow_learning=False),
        -1, 5, .05, .1, 3)
    return ContinuousEvidence(session, 2., 0., distance)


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


@pytest.mark.parametrize(
    "tail_force,first_sample,last_sample,end_print_time,expected",
    [
        (1300., 0, 1201, 12., Diagnosis.FLOW_COMPATIBLE),
        (2300., 0, 1201, 12., Diagnosis.INCONCLUSIVE),
        (1300., 20, 1201, 12., Diagnosis.INCONCLUSIVE),
        (1300., 0, 1200, 12., Diagnosis.INCONCLUSIVE),
        (1300., 0, 1201, 12.01, Diagnosis.INCONCLUSIVE),
    ],
)
def test_finalize_requires_motion_edges_and_healthy_tail(
    tail_force: float, first_sample: int, last_sample: int,
    end_print_time: float, expected: Diagnosis,
) -> None:
    d = evidence(window_mm=7., distance=24.)
    d.start_print_time = 0.
    for i in range(first_sample, last_sample):
        t = i / 100.
        d.note(Sample(t, 1300. if t <= 10.5 else tail_force), t * 2.)
    assert d.finalize(end_print_time, 24.) is expected
    assert d.finalize(end_print_time, 24.) is expected
    if first_sample == 0 and last_sample == 1201 and end_print_time == 12.:
        assert len(d.windows) == 3
        assert d.journal.windows[-1]["partial"]
        assert d.journal.windows[-1]["force_g"] == pytest.approx(tail_force - 300.)


def test_stationary_samples_do_not_dilute_anomalous_tail() -> None:
    d = evidence(window_mm=7., distance=24.)
    feed(d, 1300., end=1051)
    feed(d, 2300., start=1051, end=1201)
    for i in range(1201, 1290):
        d.note(Sample(i / 100., 1300.), 24.)
    assert d.finalize(12., 24.) is Diagnosis.INCONCLUSIVE
    assert d.journal.windows[-1]["force_g"] == pytest.approx(2000.)
