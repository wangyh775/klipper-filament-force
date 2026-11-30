"""Existing model lifecycle and serialized asynchronous checkpoint execution.
Host is the legacy Klippy adapter; no direct dependency on another controller.
"""
from __future__ import annotations

import logging
from concurrent.futures import Future
from typing import TYPE_CHECKING
from . import force_model
from .model_store import snapshot
from .tare import TARE_STRATEGY_VERSION

if TYPE_CHECKING:
    from .filament_force import FilamentForce
    from klippy.gcode import GCodeCommand


def _model_fingerprint(self: FilamentForce) -> dict[str, object]:
    return {
        "profile": self.model_profile,
        "sensor": self.sensor_name,
        "extruder": self.extruder_name,
        "speed_bins": list(self.speed_bin_edges),
        "history_n": self.history_n,
        "min_learn_windows": self.min_learn_windows,
        "detection_length": self.detection_length,
        "min_e_speed": self.min_e_speed,
        "rolling_window": self.rolling_window,
        "baseline_time": self.baseline_time,
        "tare_strategy": {
            "version": TARE_STRATEGY_VERSION,
            "duration_s": self.tare_duration,
            "reference_g": self.tare_reference_g,
            "reference_tolerance_g": self.tare_reference_tolerance_g,
        },
        "baseline_max_span_g": self.baseline_max_span_g,
        "sample_max_age_s": self.sample_max_age_s,
        "window_max_sample_gap_s": self.window_max_sample_gap_s,
        "window_min_samples": self.window_min_samples,
        "idle_reset_s": self.idle_reset_s,
        "min_learn_s": self.min_learn_s,
        "poll_interval": self.poll_interval,
        "min_delta_g": self.min_delta_g,
        "high_sigma": self.high_sigma,
        "drop_ratio": self.drop_ratio,
        "runout_max_level_g": self.runout_max_level_g,
    }


def _load_model_store(self: FilamentForce) -> None:
    result = self.model_store.load(
        self._model_fingerprint(),
        n_bins=force_model.speed_bin_count(self.speed_bin_edges),
        history_n=self.history_n,
        min_learn_windows=self.min_learn_windows,
    )
    self._model_load_state = result.state
    self._model_saved_at = result.saved_at
    if result.state in ("loaded", "legacy_tare"):
        self.books = result.books
        for tool, book in self.books.items():
            for index, hist in enumerate(book.bins):
                if hist.learned:
                    self._restored_bins[(tool, index)] = 0
                else:
                    hist.reset()
            if book.runout.learned:
                self._restored_bins[(tool, -1)] = 0
            else:
                book.runout.reset()
        logging.info(
            "filament_force model_store %s: %d tool(s); bins require validation",
            result.state, len(self.books),
        )
    elif result.state not in ("missing", "disabled"):
        logging.warning(
            "filament_force model_store %s: %s; learning fresh",
            result.state, result.reason,
        )


def _model_save_status(self: FilamentForce) -> str:
    if not self.model_persistence:
        return "disabled"
    if self._model_future is not None:
        return "pending"
    if self._model_save_error is not None:
        return "failed"
    if self._model_saved_at is not None or self._model_load_state in ("loaded", "legacy_tare"):
        return "saved"
    return "not_saved"


def _model_summary(self: FilamentForce) -> str:
    return (
        f"model_profile={self.model_profile} model_save={self._model_save_status()}"
        f" saved_at={self._model_saved_at or '-'}"
        f" pending_validation={len(self._restored_bins)}"
        f"\nmodel_file={self.model_store.path}"
    )


def _record_model_save_error(self: FilamentForce, exc: Exception, *, notify: bool = True) -> None:
    self._model_dirty = True
    error = str(exc) or type(exc).__name__
    if notify and error != self._model_save_error:
        self.gcode.respond_info(
            f"filament_force: model save failed; file={self.model_store.path}; {error}"
        )
    self._model_save_error = error


def _collect_model_save(self: FilamentForce, *, wait: bool = False, notify: bool = True) -> bool:
    future = self._model_future
    if future is None:
        return True
    if not wait and not future.done():
        return False
    self._model_future = None
    try:
        future.result()
    except Exception as exc:
        self._record_model_save_error(exc, notify=notify)
        logging.exception("filament_force model_store save failed")
    else:
        announce = (
            self._model_save_checkpoint or self._model_saved_at is None
            or self._model_save_error is not None
        )
        self._model_saved_at = self._model_snapshot_at
        self._model_save_error = None
        if announce and notify and not self.quiet:
            self.gcode.respond_info(
                f"filament_force: model saved; file={self.model_store.path}"
                f"; saved_at={self._model_saved_at}"
            )
    return True


def _queue_model_save(self: FilamentForce, *, checkpoint: bool) -> Future[None]:
    # Snapshot on reactor; only the worker owns the detached payload.
    payload = snapshot(self.books, self._model_fingerprint())
    future = self._model_writer.submit(self.model_store.save_payload, payload)
    self._model_future = future
    self._model_snapshot_at = str(payload["saved_at"])
    self._model_save_checkpoint = checkpoint
    self._model_dirty = False
    if self._model_result_timer is not None:
        self.reactor.update_timer(self._model_result_timer, self.reactor.NOW)
    return future


def _save_model_store(self: FilamentForce, *, checkpoint: bool = False) -> None:
    if not self.model_persistence:
        return
    if not self._collect_model_save() and not checkpoint:
        return
    if not self._model_dirty:
        return
    try:
        self._queue_model_save(checkpoint=checkpoint)
    except Exception as exc:
        self._record_model_save_error(exc, notify=self._model_result_timer is not None)
        logging.exception("filament_force model_store snapshot failed")


def _model_save_event(self: FilamentForce, eventtime: float) -> float:
    self._save_model_store()
    return eventtime + self.model_save_interval


def _model_result_event(self: FilamentForce, eventtime: float) -> float:
    if self._collect_model_save():
        return self.reactor.NEVER
    return eventtime + 0.2


def _rebuild_books(self: FilamentForce) -> None:
    self.books = {}
    self._restored_bins.clear()
    self._window.reset()
    self._model_dirty = True


def _handle_model_disconnect(self: FilamentForce) -> None:
    if not self.model_persistence:
        return
    # Klipper sends disconnect after the reactor has stopped and before
    # the next instance loads its model. Drain the old writer first.
    self._model_result_timer = None
    self._collect_model_save(wait=True, notify=False)
    self._save_model_store()
    self._model_writer.shutdown(wait=True)
    self._collect_model_save(notify=False)


def _persist_reset(self: FilamentForce, gcmd: GCodeCommand) -> None:
    if not self.model_persistence:
        return
    future = None
    try:
        # FIFO with any older snapshot: an old save cannot overwrite reset.
        future = self._queue_model_save(checkpoint=True)
        deadline = self.reactor.monotonic() + 5.0
        while not future.done():
            now = self.reactor.monotonic()
            if now >= deadline:
                raise TimeoutError("model reset write still pending")
            self.reactor.pause(min(now + 0.05, deadline))
        future.result()
    except Exception as exc:
        self._model_dirty = True
        if future is None:
            self._record_model_save_error(exc, notify=False)
        logging.exception("filament_force model reset persistence failed")
        raise gcmd.error(f"filament_force: reset not confirmed on disk: {exc}")
    finally:
        if future is not None and self._model_future is future:
            self._collect_model_save()

