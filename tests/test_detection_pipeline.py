"""Regression tests for independent scoring and confirmation (A2)."""
from filament_force import detection_policy, band_detection, detection_pipeline
from filament_force.band_detection import AnomalyKind, score_reference
from filament_force.confirmation import ConfirmationState
from filament_force.force_model import RollingForceHistory


def test_legacy_api_and_read_only_scoring() -> None:
    assert detection_policy.score_level is band_detection.score_level
    assert detection_policy.ToolForceBook is detection_pipeline.ToolForceBook
    model = RollingForceHistory(8, 3)
    model.windows.extend([500.] * 2)
    assert score_reference(1000., model, high_sigma=4., min_delta_g=15.) is None
    model.append(500.)
    score = score_reference(1000., model, high_sigma=4., min_delta_g=15.)
    assert score is not None and score.kind is AnomalyKind.HIGH
    assert list(model.windows) == [500.] * 3


def test_independent_confirmation_and_recovery() -> None:
    high, low = ConfirmationState(), ConfirmationState()
    assert high.note(AnomalyKind.HIGH, 3, 2) is None
    assert high.suspect and high.anomalous_streak == 1
    assert low.anomalous_streak == 0 and not low.suspect
    assert high.note(AnomalyKind.NONE, 3, 2) is None
    assert high.suspect and high.healthy_streak == 1
    assert high.note(AnomalyKind.NONE, 3, 2) is None
    assert not high.suspect and high.healthy_streak == 0
    for _ in range(2):
        assert low.note(AnomalyKind.LOW, 3, 2) is None
    assert low.note(AnomalyKind.LOW, 3, 2) is AnomalyKind.LOW
    assert low.anomalous_streak == 0 and not low.suspect


def test_post_update_high_reference_and_frozen_learning() -> None:
    book = detection_policy.ToolForceBook(2, 8, 3)
    book.bins[0].windows.extend([500.] * 3)
    book.runout.windows.extend([500.] * 3)
    def observe(force: float, allow: bool = True) -> AnomalyKind | None:
        return book.observe(force, .8, (1.,), short_bead=False, high_sigma=4.,
                            min_delta_g=15., confirm_windows=3,
                            recover_windows=2, allow_learn=allow)
    assert observe(600.) is None
    assert book.last_high_band is not None and book.last_high_band.mean == 525.
    assert book.bins[0].last_z_score == 2.5  # pre-update status
    assert observe(520., False) is None
    assert list(book.bins[0].windows) == [500., 500., 500., 600.]
    for _ in range(2):
        assert observe(1000., False) is None
    assert observe(1000., False) is AnomalyKind.HIGH
    assert list(book.runout.windows) == [500., 500., 500., 600.]


def test_book_confirmation_legacy_fields_share_one_state() -> None:
    book = detection_policy.ToolForceBook(2, 8, 3)
    book.jam_streak = 2
    book.jam_suspect = True
    book.runout.anomalous_streak = 1
    book.runout.append(500.)
    assert book.jam_confirmation.anomalous_streak == 2
    assert book.runout.confirmation.anomalous_streak == 1
    book.clear_streaks()
    assert book.jam_streak == 0 and not book.jam_suspect
    assert book.runout.anomalous_streak == 0
    assert list(book.runout.windows) == [500.]
