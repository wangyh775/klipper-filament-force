from filament_force.signal_core import Sample
from filament_force.tare import TareCapture


def capture(values: list[float]) -> TareCapture:
    result = TareCapture(1., 1.2, 100., .05)
    for i, value in enumerate(values):
        result.note(Sample(1. + .04 * i, value))
    return result


def test_tare_signed_mean_and_coverage() -> None:
    assert capture([-100., -102., -98., -100., -100., -100.]).finish() == -100.


def test_tare_rejects_unstable_load() -> None:
    assert capture([0., 0., 150., 0., 0., 0.]).finish() is None


def test_tare_rejects_gap_and_missing_edges() -> None:
    result = TareCapture(1., 1.2, 100., .05)
    for t in (1., 1.01, 1.02, 1.19, 1.2):
        result.note(Sample(t, 20.))
    assert result.finish() is None
    assert capture([20., 20., 20., 20.]).finish() is None
