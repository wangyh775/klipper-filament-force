"""Loss-aware, asynchronous capture of Kalico LoadCell client messages."""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import math
import queue
import threading
import time
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .signal_core import Sample

MODES = {"printing", "extruding", "learning", "manual"}
HEADERS = {
    "force": "batch,time_s,force_g,adc_counts,tare_counts,force_ref_g,delta_g,"
             "fresh,layer,tool,window_id,manual,forward,channels_json",
    "motion": "batch,host_s,print_time_s,e_time_s,e_mm,e_mm_s,flow_mm3_s,"
              "x_mm,y_mm,z_mm,xyz_speed_mm_s,nozzle_c,target_c,bed_c,chamber_c,state",
    "learning": "window_id,host_s,print_time_s,layer,tool,bin,e_mm_s,force_g,"
                "mean_g,stddev_g,bin_accepted,runout_accepted,reason,trip,jam_exempt,z_score",
    "batches": "batch,host_s,rows,errors,overflows",
}


class Session:
    """One producer on the reactor and one file owner. No disk IO on the reactor."""

    def __init__(self, root: Path, modes: set[str], meta: dict[str, Any],
                 flush_s: float, quota: int):
        self.root, self.modes, self.meta = root, modes, meta
        self.flush_s, self.quota = flush_s, quota
        self.duration_s: float | None = None
        self.started = time.monotonic()
        self.path = root / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-")
                            + uuid4().hex[:10])
        self.q: queue.Queue[tuple[str, Any]] = queue.Queue(128)
        self.closing = threading.Event()
        self.error = ""
        self.closed = False
        self.end_reason = ""
        self.received = self.written = self.dropped = self.lost_messages = 0
        self.driver_flags = 0
        self.stale_rows = 0
        self.gaps = self.invalid = self.nonmonotonic = self.missing_adc = 0
        self.max_gap = 0.
        self.first: float | None = None
        self.last: float | None = None
        self.timed = 0
        self.sps = meta.get("nominal_sps") or 0
        self.pending: list[tuple[tuple[Any, ...], bool]] = []
        self.pending_id = 0
        self.thread = threading.Thread(target=self._run, daemon=True, name="force-recorder")
        self.thread.start()

    def put(self, kind: str, data: Any, samples: int = 0) -> None:
        self.received += samples
        try:
            if self.closing.is_set():
                return
            self.q.put_nowait((kind, data))
        except queue.Full:
            self.dropped += samples
            self.lost_messages += 1
            if self.lost_messages == 1:
                logging.warning("filament_force recording queue full; capture incomplete")

    def close(self, reason: str) -> None:
        self.duration_s = time.monotonic() - self.started
        self.end_reason = reason
        self.closing.set()

    def summary(self) -> dict[str, Any]:
        span = self.last - self.first if self.last is not None and self.first is not None else 0.
        return dict(nonfresh_rows=self.stale_rows, driver_flagged_batches=self.driver_flags, received_rows=self.received, written_rows=self.written,
                    queue_dropped_rows=self.dropped, lost_messages=self.lost_messages,
                    invalid_rows=self.invalid, missing_adc=self.missing_adc,
                    nonmonotonic=self.nonmonotonic, gap_count=self.gaps, max_gap_s=self.max_gap,
                    first_time_s=self.first, last_time_s=self.last,
                    observed_hz=(self.timed - 1) / span if span > 0 else None,
                    error=self.error, directory=str(self.path))

    def _metadata(self, closed: bool) -> None:
        data = dict(self.meta, duration_s=self.duration_s, modes=sorted(self.modes), closed=closed,
                    end_reason=self.end_reason, **self.summary())
        tmp = self.path / "metadata.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),
                       encoding="utf-8")
        tmp.replace(self.path / "metadata.json")

    def _emit(self, row: tuple[Any, ...]) -> None:
        self.csv["force"].writerow(row)
        self.written += 1

    def _release(self, accepted: bool) -> None:
        for row, selected in self.pending:
            if selected or (accepted and row[10] == self.pending_id):
                self._emit(row)
        self.pending.clear()
        self.pending_id = 0

    def _batch(self, data: Any) -> None:
        batch, host_s, rows, errors, overflows, ref, tool, manual, motion, window_id = data
        if errors or overflows:
            self.driver_flags += 1
        self.csv["batches"].writerow((batch, host_s, len(rows), errors, overflows))
        self.csv["motion"].writerow((batch, host_s, *motion))
        forward = motion[3] is not None and motion[3] > 0
        selected = manual or "printing" in self.modes or ("extruding" in self.modes and forward)
        if self.pending_id and self.pending_id != window_id:
            self._release(False)
        for cells, fresh, layer, used in rows:
            sample = Sample.from_raw(cells)
            if sample is None:
                self.invalid += 1
                self._event({"kind": "invalid_sample", "batch": batch, "raw": repr(cells)})
                continue
            t, force = sample
            if not fresh:
                self.stale_rows += 1
            if self.last is not None:
                dt = t - self.last
                self.max_gap = max(self.max_gap, dt)
                if dt <= 0:
                    self.nonmonotonic += 1
                elif self.sps and dt > 1.5 / self.sps:
                    self.gaps += 1
                    self._event({"kind": "sample_gap", "time_s": t, "gap_s": dt})
            if self.first is None:
                self.first = t
            self.last = t
            self.timed += 1
            adc = cells[2] if len(cells) > 2 else None
            if adc is None:
                self.missing_adc += 1
            row = (batch, t, force, adc, cells[3] if len(cells) > 3 else None,
                   ref, force - ref if ref is not None else None, int(fresh), layer,
                   tool, window_id if used else None, int(manual), int(forward),
                   json.dumps(cells[4:], separators=(",", ":")))
            # Only filtered captures need to wait for the learning decision.
            if "learning" in self.modes and used and not selected:
                self.pending_id = window_id
            if self.pending_id:
                if len(self.pending) >= 100000:
                    raise RuntimeError("learning buffer limit exceeded")
                self.pending.append((row, selected))
            elif selected:
                self._emit(row)

    def _event(self, data: Any) -> None:
        self.events.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")

    def _write(self, kind: str, data: Any) -> None:
        if kind == "batch":
            self._batch(data)
        elif kind == "learning":
            self.csv[kind].writerow(data)
            if self.pending_id == data[0]:
                self._release(bool(data[10] or data[11]))
        elif kind == "event":
            self._event(data)

    def _run(self) -> None:
        try:
            self.path.mkdir(parents=True)
            used = sum(p.stat().st_size for p in self.root.rglob("*")
                       if p.is_file() and not p.is_symlink())
            if used >= self.quota:
                raise OSError("recording quota reached; archive existing data")
            source = hashlib.sha256()
            for file in sorted(Path(__file__).parent.glob("*.py")):
                source.update(file.name.encode())
                source.update(file.read_bytes())
            self.meta["source_sha256"] = source.hexdigest()
            self._metadata(False)
            with ExitStack() as stack:
                def output(name: str) -> Any:
                    return stack.enter_context((self.path / name).open("x", newline="", encoding="utf-8"))
                self.events = output("events.jsonl")
                files = {key: output(key + ".csv") for key in HEADERS}
                self.csv = {key: csv.writer(f) for key, f in files.items()}
                for key, header in HEADERS.items():
                    self.csv[key].writerow(header.split(","))
                deadline = time.monotonic() + self.flush_s
                while True:
                    done = self.closing.is_set() and self.q.empty()
                    if done:
                        self._release(False)
                    else:
                        try:
                            item = self.q.get(timeout=.2)
                        except queue.Empty:
                            pass
                        else:
                            self._write(*item)
                    if done or time.monotonic() >= deadline:
                        size = used
                        for stream in [*files.values(), self.events]:
                            stream.flush()
                            size += stream.tell()
                        if size >= self.quota:
                            raise OSError("recording quota reached; archive existing data")
                        if done:
                            break
                        self._metadata(False)
                        deadline = time.monotonic() + self.flush_s
            self.meta["end_utc"] = datetime.now(timezone.utc).isoformat()
            self._metadata(True)
            self.closed = True
        except Exception as exc:
            self.error = str(exc)
            self.closing.set()
            logging.exception("filament_force recording failed; monitoring continues")
            try:
                self._metadata(False)
            except Exception:
                logging.exception("filament_force could not update capture metadata")


class Recorder:
    """Klippy adapter. Only the reactor accesses printer objects."""

    def __init__(self, host: Any, config: Any):
        self.host = host
        self.modes = {m.strip() for m in config.get("mode", "printing").split(",")}
        if not self.modes <= MODES:
            raise config.error("recording mode must list printing, extruding, learning or manual")
        self.enabled = config.getboolean("enabled", False)
        self.root = Path(config.get("directory", "~/printer_data/filament_force_data")).expanduser()
        if not self.root.is_absolute() or self.root == self.root.parent:
            raise config.error("recording directory must be an absolute subdirectory")
        self.flush_s = config.getfloat("flush_interval", 5., above=0., maxval=60.)
        gb = config.getfloat("max_storage_gb", 5., above=0.)
        if not math.isfinite(gb) or not math.isfinite(self.flush_s):
            raise config.error("recording settings must be finite")
        self.quota = int(gb * 1e9)
        self.chamber = config.get("chamber_sensor", "")
        self.material = config.get("material", "")
        self.session: Session | None = None
        self.manual = self.job = False
        self.batch_index = 0
        self.last_e: tuple[float, float] | None = None
        self.error = ""
        host.gcode.register_command("FILAMENT_FORCE_RECORD", self.command,
                                    desc="ACTION=START, STOP or STATUS for raw force capture")
        if self.enabled:
            register = host.printer.register_event_handler
            register("print_stats:start_printing", self.start_job)
            for name in ("complete_printing", "cancelled_printing", "error_printing", "reset"):
                register("print_stats:" + name, lambda *_, reason=name: self.end_job(reason))
            register("klippy:shutdown", lambda *_: self.stop("shutdown"))
            register("klippy:disconnect", self.disconnect)

    @property
    def active(self) -> bool:
        return self.session is not None and not self.session.closing.is_set()

    def status(self) -> dict[str, Any]:
        return dict(enabled=self.enabled, active=self.active, manual=self.manual,
                    closed=self.session.closed if self.session else False,
                    modes=sorted(self.modes), start_error=self.error,
                    **(self.session.summary() if self.session else {}))

    def start_job(self, *_: Any) -> None:
        if not (self.modes - {"manual"}) or self.job:
            return
        if self.active:
            self.stop("new_job")
        self.job = True
        self._start()

    def end_job(self, reason: str) -> None:
        if self.job or (reason != "reset" and self.manual):
            self.stop(reason)

    def stop(self, reason: str) -> None:
        self.manual = self.job = False
        if self.session and self.active:
            self.session.close(reason)

    def disconnect(self, *_: Any) -> None:
        self.stop("disconnect")
        if self.session:
            self.session.thread.join(timeout=2.)

    def _start(self) -> None:
        h = self.host
        try:
            cell = h._load_cell
            if cell is None:
                raise RuntimeError("load cell unavailable")
            if not h._client_attached:
                cell.add_client(h._force_client)
                h._client_attached = True
            stats = h.printer.lookup_object("print_stats", None)
            rate = getattr(getattr(cell, "sensor", None), "get_samples_per_second", None)
            meta = dict(schema=1, start_utc=datetime.now(timezone.utc).isoformat(),
                        filename=getattr(stats, "filename", "") if self.job else "",
                        material=self.material, nominal_sps=rate() if rate else None,
                        counts_per_gram=getattr(cell, "counts_per_gram", None),
                        reference_tare_counts=getattr(cell, "reference_tare_counts", None),
                        filament_area_mm2=getattr(h._extruder, "filament_area", None),
                        **{k: getattr(h, k, None) for k in (
                            "sensor_name", "extruder_name", "model_profile", "model_learning",
                            "learn_from_layer", "history_n", "speed_bin_edges", "sigma_jam",
                            "runout_detection", "detection_length", "rolling_window",
                            "tare_reference_g", "oh_shit_force", "jam_dwell_s", "poll_interval")})
            self.batch_index, self.last_e, self.error = 0, None, ""
            meta["capture_scope"] = "job" if self.job else "manual"
            self.session = Session(self.root, self.modes, meta, self.flush_s, self.quota)
        except Exception as exc:
            self.error = str(exc)
            self.manual = self.job = False
            logging.exception("Failed to start filament force recording")

    def command(self, gcmd: Any) -> None:
        action = gcmd.get("ACTION", "STATUS").upper()
        if action in ("START", "STOP"):
            if not self.enabled or "manual" not in self.modes:
                raise gcmd.error("Enable recording and include manual in mode")
            self.manual = action == "START"
            if self.manual and not self.active:
                self._start()
            if self.active and self.session:
                self.session.put("event", dict(kind=action, host_s=self.host.reactor.monotonic()))
            if not self.manual and not self.job:
                self.stop("manual")
        elif action != "STATUS":
            raise gcmd.error("Use ACTION=START, STOP or STATUS")
        gcmd.respond_info("filament_force recording " + json.dumps(self.status()))

    def _motion(self, now: float, t: float | None) -> tuple[Any, ...]:
        h = self.host
        def status(name: str) -> Any:
            obj = h.printer.lookup_object(name, None) if name else None
            return obj.get_status(now) if obj else {}
        nozzle = status(h.extruder_name)
        motion = status("motion_report")
        xyz = motion.get("live_position") or (None, None, None)
        pos = speed = flow = None
        if h._extruder is not None and t is not None:
            pos = h._extruder.find_past_position(t)
            if self.last_e and t > self.last_e[0]:
                speed = (pos - self.last_e[1]) / (t - self.last_e[0])
                area = getattr(h._extruder, "filament_area", None)
                if area:
                    flow = speed * area
            if self.last_e is None or t > self.last_e[0]:
                self.last_e = t, pos
        return (h._estimated_print_time(now) if h._estimated_print_time else None,
                t, pos, speed, flow, *xyz[:3], motion.get("live_velocity"),
                nozzle.get("temperature"), nozzle.get("target"),
                status("heater_bed").get("temperature"), status(self.chamber).get("temperature"),
                getattr(h.printer.lookup_object("print_stats", None), "state", "manual"))

    def capture(self, msg: Any, now: float, fresh: list[Sample], used: set[float]) -> None:
        if not self.session or not self.active:
            return
        try:
            h = self.host
            self.batch_index += 1
            accepted = {s.timestamp for s in fresh}
            rows = []
            t = None
            for raw in msg.get("data", []):
                point = Sample.from_raw(raw)
                if point is None:
                    rows.append((raw, False, None, False))
                    continue
                t = point.timestamp
                valid = t in accepted
                accepted.discard(t)
                rows.append((tuple(raw), valid, h._layers.at(t), valid and t in used))
            try:
                if self.last_e is None and rows and h._extruder is not None:
                    first = Sample.from_raw(rows[0][0])
                    if first:
                        self.last_e = (first.timestamp, h._extruder.find_past_position(first.timestamp))
                motion = self._motion(now, t)
            except Exception as exc:
                motion = (None,) * 14
                self.session.put("event", dict(kind="motion_error", host_s=now, error=str(exc)))
            data = (self.batch_index, now, rows, msg.get("errors"), msg.get("overflows"),
                    h._force_ref if h._force_ref_locked else None,
                    h.active_tool, self.manual, motion, h._window.window_id)
            self.session.put("batch", data, len(rows))
        except Exception as exc:
            self.error = str(exc)
            self.stop("capture_error")
            logging.exception("force recorder stopped; monitoring continues")
