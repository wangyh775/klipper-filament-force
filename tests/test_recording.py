import csv
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock

import pytest

from filament_force.recording import Recorder, Session
from filament_force.signal_core import iter_load_cell_samples
from test_section_config import Config


def records(path, name="force"):
    with (path / (name + ".csv")).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def make_recorder(root, modes="printing,extruding,learning,manual"):
    cfg = Config({"filament_force_recording": {
        "mode": modes, "directory": str(root), "enabled": True,
        "material": "PEEK", "chamber_sensor": "chamber",
    }}, name="filament_force_recording")
    objects = {
        "print_stats": SimpleNamespace(filename="part.gcode", state="printing"),
        "extruder": SimpleNamespace(get_status=lambda now: dict(temperature=403., target=405.)),
        "chamber": SimpleNamespace(get_status=lambda now: dict(temperature=89.)),
    }
    h = SimpleNamespace(
        printer=Mock(), gcode=Mock(), reactor=SimpleNamespace(monotonic=lambda: 200.),
        _load_cell=SimpleNamespace(add_client=Mock(), sensor=SimpleNamespace(
            get_samples_per_second=lambda: 660)),
        _force_client=Mock(), _client_attached=False,
        _extruder=SimpleNamespace(filament_area=2., find_past_position=lambda t: t * 3),
        _estimated_print_time=lambda now: now - 100., _force_ref_locked=True, _force_ref=5.,
        active_tool=0, _layers=SimpleNamespace(at=lambda t: 2),
        extruder_name="extruder", _window=SimpleNamespace(window_id=7))
    h.printer.lookup_object.side_effect = objects.get
    return Recorder(h, cfg)


def finish(rec):
    session = rec.session
    rec.disconnect()
    assert not session.thread.is_alive()
    assert not session.error
    return session.path, json.loads((session.path / "metadata.json").read_text())


def command(rec, action):
    cmd = Mock()
    cmd.get.return_value = action
    rec.command(cmd)


def test_full_rate_all_modes_no_duplicates(tmp_path):
    rec = make_recorder(tmp_path)
    rec.start_job()
    session = rec.session
    rec.start_job()  # resume
    command(rec, "START")
    assert rec.session is session
    for batch in range(10):
        rows = [[100. + i / 660., -2., -10000 + i, 340, -2., -10000 + i]
                for i in range(batch * 66, (batch + 1) * 66)]
        msg = dict(data=rows, errors=0, overflows=0)
        rec.capture(msg, 200. + batch / 10, iter_load_cell_samples(msg), {rows[0][0]})
        if batch == 4:
            command(rec, "STOP")
            assert rec.active
    rec.end_job("complete_printing")
    path, meta = finish(rec)
    assert meta["nominal_sps"] == 660
    assert meta["closed"] and meta["gap_count"] == meta["queue_dropped_rows"] == 0
    assert meta["observed_hz"] == pytest.approx(660)
    assert meta["received_rows"] == meta["written_rows"] == 660
    data = records(path)
    assert [int(r["adc_counts"]) for r in data] == list(range(-10000, -9340))
    assert [float(r["time_s"]) for r in data] == [100 + i / 660. for i in range(660)]
    assert data[0]["delta_g"] == "-7.0" and data[0]["window_id"] == "7"
    assert data[1]["window_id"] == "" and data[-1]["manual"] == "0"
    assert json.loads(data[0]["channels_json"]) == [-2., -10000]
    motion = records(path, "motion")
    assert len(motion) == 10 and motion[0]["chamber_c"] == "89.0"
    assert float(motion[1]["flow_mm3_s"]) == pytest.approx(6)
    rec.host._load_cell.add_client.assert_called_once()
    audit = runpy.run_path(str(Path(__file__).resolve().parents[1] / "check_recording.py"))["audit"]
    assert audit(path)["issues"] == []
    lines = (path / "force.csv").read_bytes().splitlines(keepends=True)
    (path / "force.csv").write_bytes(b"".join(lines[:20] + lines[21:]))
    assert audit(path)["gaps"] == 1
    assert audit(path)["issues"]


def test_loss_indicators_and_manual_session(tmp_path):
    rec = make_recorder(tmp_path, "manual")
    rec.start_job()
    assert not rec.active
    command(rec, "START")
    rec.capture(dict(data=[[1., 3.], [2., 4.], [2., 4.], []], overflows=1),
                101., [], set())
    command(rec, "STOP")
    path, meta = finish(rec)
    assert meta["driver_flagged_batches"] == meta["invalid_rows"] == 1
    assert meta["gap_count"] == meta["nonmonotonic"] == 1
    assert meta["missing_adc"] == 3
    assert all(row["fresh"] == "0" for row in records(path))


def test_learning_mode_only_accepted_samples(tmp_path):
    rec = make_recorder(tmp_path, "learning")
    rec.start_job()
    for i in (7, 8):
        rec.host._window.window_id = i
        msg = dict(data=[[i, 20., 123, 10], [i + .0015, 20., 125, 10]])
        rec.capture(msg, 201., iter_load_cell_samples(msg), {float(i)})
        rec.session.put("learning", (i, 201., i, 2, 0, 1, 3, 20, 10, 1,
                                     0, int(i == 8), "test", "", 0, 0))
    path, meta = finish(rec)
    assert meta["written_rows"] == 1
    assert records(path)[0]["window_id"] == "8"
    assert len(records(path, "learning")) == 2


def test_extruding_only(tmp_path):
    rec = make_recorder(tmp_path, "extruding")
    rec.start_job()
    rec.capture(dict(data=[[1., 1.], [1.01, 2.]]), 101., [], set())
    rec.host._extruder.find_past_position = lambda t: 0.
    rec.capture(dict(data=[[1.02, 1.]]), 102., [], set())
    path, meta = finish(rec)
    assert meta["written_rows"] == 2
    assert all(row["forward"] == "1" for row in records(path))


def test_quota_stops_writer_and_preserves_files(tmp_path):
    old = tmp_path / "old.csv"
    old.write_bytes(b"preserve")
    session = Session(tmp_path, {"printing"}, {}, .2, 4)
    session.thread.join(3)
    assert "quota" in session.error
    assert old.read_bytes() == b"preserve"
    assert not json.loads((session.path / "metadata.json").read_text())["closed"]


def test_reject_invalid_mode(tmp_path):
    with pytest.raises(ValueError):
        make_recorder(tmp_path, "printing,typo")


def test_real_client_to_model_window(tmp_path):
    from filament_force.filament_force import load_config

    cfg = Config({"filament_force": {"model_persistence": False, "model_learning": True,
                                    "z_ownership_file": str(tmp_path / "z.json"),
                                    "detection_length": 2.0, "min_learn_s": 0.},
                  "filament_force_recording": {"enabled": True, "mode": "printing,learning",
                                               "directory": str(tmp_path)}})
    h = cast(Any, load_config(cast(Any, cfg)))
    h._load_cell = SimpleNamespace(add_client=Mock(), sensor=SimpleNamespace(
        get_samples_per_second=lambda: 660))
    h.printer.lookup_object.side_effect = lambda name, default=None: default
    h._extruder = SimpleNamespace(filament_area=2., find_past_position=lambda t: t * 4.)
    h._estimated_print_time = lambda now: now
    h._armed = h._force_ref_locked = True
    h._force_ref = 10.
    h._layers.mark(2, lambda cb: cb(1.))
    rec = h._recorder
    rec.start_job()
    try:
        h._poll_event(10.)
        h._poll_event(10.25)
        for b in range(3):
            h.reactor.monotonic.return_value = 10.35 + b / 10
            assert h._force_client({"data": [[10.25 + i / 660., 20., 123, 0]
                                              for i in range(66 * b, 66 * (b + 1))]})
        h._poll_event(10.55)
    finally:
        path, meta = finish(rec)
    assert meta["written_rows"] == 198
    result, = records(path, "learning")
    assert result["bin_accepted"] == result["runout_accepted"] == "1"
    assert result["force_g"] == "10.0"
    assert all(r["window_id"] == result["window_id"] for r in records(path))


def test_queue_pressure_is_reported_without_blocking(tmp_path, monkeypatch):
    import queue
    rec = make_recorder(tmp_path)
    rec.start_job()
    monkeypatch.setattr(rec.session.q, "put_nowait", Mock(side_effect=queue.Full))
    rec.capture(dict(data=[[1., 1.]]), 101., [], set())
    _, meta = finish(rec)
    assert meta["lost_messages"] == meta["queue_dropped_rows"] == 1
