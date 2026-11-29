"""Regression tests for extracted policy/model boundaries."""
from filament_force import force_signal, force_model, detection_policy
from filament_force.learning_policy import admit_history_window
from filament_force.first_layer import FirstLayerZControl
from filament_force.z_strategy import fixed_step


def test_legacy_exports_are_same_objects() -> None:
    assert force_signal.ToolForceBook is detection_policy.ToolForceBook
    assert force_signal.ToolForceHistory is detection_policy.ToolForceHistory
    assert force_signal.score_level is detection_policy.score_level
    assert force_signal.speed_bin_index is force_model.speed_bin_index


def test_rolling_model_has_no_detection_state() -> None:
    model = force_model.RollingForceHistory(3, 2)
    assert not model.learned
    for level in (100., 200., 300., 400.):
        model.append(level)
    assert model.learned
    assert list(model.windows) == [200., 300., 400.]
    assert model.mean_stdev().mean == 300.
    assert not hasattr(model, "anomalous_streak")


def test_legacy_learning_admission() -> None:
    assert admit_history_window(allowed=True, learned=False, normal=False,
                                level_g=1., mean_g=100.)
    assert admit_history_window(allowed=True, learned=True, normal=True,
                                level_g=90., mean_g=100.)
    assert not admit_history_window(allowed=True, learned=True, normal=True,
                                    level_g=89., mean_g=100.)
    assert not admit_history_window(allowed=True, learned=True, normal=False,
                                    level_g=100., mean_g=100.)


def test_learning_disabled_does_not_disable_detection() -> None:
    book = detection_policy.ToolForceBook(2, 16, 5)
    book.bins[0].windows.extend([500.] * 5)
    book.runout.windows.extend([500.] * 5)
    def observe(force: float) -> detection_policy.AnomalyKind | None:
        return detection_policy.observe_restored(
            book, {}, -1, force, .8, (1.,), short_bead=False,
            high_sigma=4., min_delta_g=15., confirm_windows=3,
            recover_windows=2, drop_ratio=.35, runout_max_level_g=80.,
            trip_high=True, allow_learn=False)
    assert observe(520.) is None
    assert len(book.bins[0].windows) == 5
    assert observe(1000.) is None
    assert observe(1000.) is None
    assert observe(1000.) is detection_policy.AnomalyKind.HIGH
    assert list(book.bins[0].windows) == [500.] * 5


def test_fixed_recovery_step_retains_bounds() -> None:
    ctl = FirstLayerZControl(enabled=True)
    assert fixed_step(step_mm=.02, applied_mm=.04, max_total_mm=.06) == .02
    assert fixed_step(step_mm=.02, applied_mm=.05, max_total_mm=.06) is None
    assert ctl.recovery_step(first_layer_confirmed=True, now=100.,
                             max_total_mm=.06, pulse_means_g=[1000.]) == .02
    assert ctl.recovery_step(first_layer_confirmed=False, now=100.,
                             max_total_mm=.06, pulse_means_g=[1000.]) is None
    assert ctl.recovery_step(first_layer_confirmed=True, now=100.,
                             max_total_mm=.06, pulse_means_g=[2001.]) is None
    ctl.record_adjustment(100.)
    assert ctl.recovery_step(first_layer_confirmed=True, now=109.,
                             max_total_mm=.06, pulse_means_g=[1000.]) is None
