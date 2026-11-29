"""Framework extraction checks; existing suites remain the behavior baseline."""
from filament_force import detection_policy, force_model, force_signal, signal_core
from filament_force.context import OperatingContext
from filament_force.learning_policy import update_history
from filament_force.calibration import OhShitCal, SpikeCheck
from filament_force.filament_force import OhShitCal as LegacyCal, SpikeCheck as LegacySpike


def test_compatibility_and_composition() -> None:
    assert force_signal.Sample is signal_core.Sample
    assert force_signal.EWindowAccumulator is signal_core.EWindowAccumulator
    assert LegacyCal is OhShitCal and LegacySpike is SpikeCheck
    hist = detection_policy.ToolForceHistory(3, 2)
    assert isinstance(hist.model, force_model.RollingForceHistory)
    assert not isinstance(hist, force_model.RollingForceHistory)
    assert hist.windows is hist.model.windows
    hist.append(100.)
    hist.append(200.)
    assert hist.learned and hist.mean_stdev().mean == 150.
    hist.anomalous_streak = 2
    hist.reset()
    assert not hist.learned and hist.anomalous_streak == 0


def test_learning_policy_owns_sample_admission() -> None:
    model = force_model.RollingForceHistory(3, 2)
    update_history(model, allowed=False, learned=False, normal=True,
                   level_g=100., mean_g=0.)
    assert model.window_count == 0
    update_history(model, allowed=True, learned=False, normal=True,
                   level_g=100., mean_g=0.)
    assert list(model.windows) == [100.]
    update_history(model, allowed=True, learned=True, normal=True,
                   level_g=89., mean_g=100.)
    assert list(model.windows) == [100.]


def test_future_context_is_unknown_not_assumed() -> None:
    context = OperatingContext(tool=0, eventtime=1., extrusion_speed=2., short_bead=False)
    assert context.layer is None and context.corner_angle is None
    assert context.xy_acceleration is None and context.extrusion_acceleration is None


def test_legacy_confirmation_order_when_bin_matures() -> None:
    book = detection_policy.ToolForceBook(2, 3, 2)
    book.bins[0].append(100.)
    trip = book.observe(100., .5, (1.,), short_bead=False, high_sigma=4.,
                        min_delta_g=15., confirm_windows=3, recover_windows=2)
    assert trip is None and book.bins[0].learned
    assert book.last_high_band is not None
