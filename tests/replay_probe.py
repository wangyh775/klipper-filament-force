"""Deterministic behavioral probe shared by baseline and candidate subprocesses.

Do not import candidate-only modules here. Compare observable results, not
Python class identity, wall-clock save timestamps or random UUIDs.
"""
from __future__ import annotations

from dataclasses import asdict
from contextlib import nullcontext
from copy import deepcopy
import json
import asyncio
import random
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, TypedDict
from unittest.mock import Mock, AsyncMock

from filament_force.force_signal import (
    ToolForceBook, ToolForceHistory, Sample, EWindowAccumulator,
    observe_restored, gate_unretract, iter_load_cell_samples, TripKind,
)
from filament_force.model_store import ModelStore, snapshot, decode
from filament_force.free_air import FreeAirDiagnostic
from filament_force.first_layer import FirstLayerZControl
from filament_force.recovery import ForceReference, Recovery, shifted_pause_state
from filament_force.protection import SampleHealth, StableBaseline
from filament_force.events import EventJournal
from filament_force_events import FilamentForceEvents, KINDS
from filament_force.pause import MonitorActions
from filament_force.pause_context import PauseContext
from filament_force.z_ownership import ZOwnership
from filament_force.filament_force import FilamentForce, OhShitCal, SpikeCheck

EDGES = (1., 2., 4., 7.)
PROFILE: dict[str, object] = {"profile": "synthetic-PEEK", "speed_bins": list(EDGES)}
class ScoreArgs(TypedDict):
    high_sigma: float
    min_delta_g: float
    drop_ratio: float
    runout_max_level_g: float


SCORE: ScoreArgs = {"high_sigma": 4., "min_delta_g": 15., "drop_ratio": .35,
         "runout_max_level_g": 80.}


def hist(h: ToolForceHistory) -> dict[str, Any]:
    return {"samples": list(h.windows), "stats": list(h.mean_stdev()),
            "learned": h.learned, "last_level": h.last_level,
            "last_z": h.last_z_score, "last_kind": h.last_kind.value,
            "anomalous": h.anomalous_streak, "healthy": h.healthy_streak,
            "suspect": h.suspect}


def state(b: ToolForceBook) -> dict[str, Any]:
    return {"bins": [hist(h) for h in b.bins], "runout": hist(b.runout),
            "last_bin": b.last_bin, "jam_streak": b.jam_streak,
            "jam_healthy": b.jam_healthy_streak, "jam_suspect": b.jam_suspect,
            "last_confirmation": b.last_confirmation_time,
            "high_band": asdict(b.last_high_band) if b.last_high_band else None}


def detection(seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    books = {tool: ToolForceBook(5, 16, 5) for tool in (-1, 0, 1)}
    pending: dict[tuple[int, int], int] = {}
    records: list[Any] = []
    time = 0.
    # Mature every speed bin before seeded mixed operation.
    for tool, book in books.items():
        for i, speed in enumerate((.8, 1.5, 3., 5., 8.)):
            for n in range(7):
                trip = book.observe(500.+i*20+n, speed, EDGES, short_bead=False,
                                    confirm_windows=3, recover_windows=2, **SCORE)
                records.append([tool, trip, state(book)])
    for n in range(1000):
        tool = rng.choice((-1, 0, 1))
        book = books[tool]
        speed = rng.choice((.8, 1., 1.5, 2., 3., 4., 6., 7., 8.))
        force = rng.choice((0., 15., 80., 200., 500., 530., 580., 1000., 4500.))
        force += rng.uniform(0., 5.)
        if n % 47 == 0:
            force = float("nan")
        if n % 71 == 0:
            speed = float("inf")
        time += rng.choice((.25, 1., 2., 31.))
        if n % 43 == 0:
            time -= 2.
        if n % 127 == 0:
            payload = snapshot(books, PROFILE)
            restored = decode(payload, PROFILE, n_bins=5, history_n=16, min_learn_windows=5)
            assert restored.state == "loaded"
            books = restored.books
            book = books[tool]
            pending = {(t, i): 0 for t, b in books.items()
                       for i, h in enumerate(b.bins) if h.learned}
            pending.update({(t, -1): 0 for t, b in books.items() if b.runout.learned})
        if n % 113 == 0:
            book.clear_streaks()
        if n % 211 == 0:
            book.reset()
            pending = {k: v for k, v in pending.items() if k[0] != tool}
        trip = observe_restored(
            book, pending, tool, force, speed, EDGES, short_bead=n % 11 == 0,
            confirm_windows=3, recover_windows=2, trip_high=n % 13 != 0,
            eventtime=time, max_gap_s=30., allow_learn=n % 7 != 0, **SCORE)
        records.append([tool, trip, state(book), sorted([list(k)+[v] for k,v in pending.items()]),
                        n % 13 != 0])
    payload = snapshot(books, PROFILE)
    del payload["saved_at"]
    return {"records": records, "snapshot": payload}


def signal() -> dict[str, Any]:
    rng = random.Random(2026)
    window = EWindowAccumulator(2., .05)
    remaining = 0.
    output: list[Any] = []
    now = 0.
    for i in range(400):
        now += .25
        delta = rng.choice((-.5, 0., .2, .5, 1.))
        forward, remaining, reset = gate_unretract(delta, remaining)
        if reset:
            window.reset()
        if forward <= 0.:
            window.note_idle(.5 if i % 3 else .1, .3)
        else:
            for j in range(10):
                if i % 17 == 0 and j in (3,4,5):
                    continue
                window.add_force(Sample(now+j*.02, 1000.+rng.uniform(400.,600.)))
        completed = window.add_forward_e(forward, 1000., e_speed=forward/.25, eventtime=now)
        output.append([remaining, reset, list(completed) if completed else None,
                       completed.qualified(min_samples=5, max_gap_s=.05, edge_allowance_s=.3) if completed else None,
                       window.e_accum, window.level_n])
    health, baseline = SampleHealth(), StableBaseline()
    for i,(timestamp, now, force) in enumerate(((1.,1.,1000.),(1.,2.,1000.),(.9,2.1,1000.),
                (2.1,2.2,1000.),(2.2,4.,1000.),(5.,4.,1000.),(4.,4.1,1000.),
                (4.02,4.1,1500.),(4.04,4.1,1000.))):
        valid = health.note(timestamp, now, estimated=now, max_age_s=1.)
        ref = baseline.note(Sample(timestamp, force), .15,100.) if valid else None
        output.append([valid, ref, health.age(now), health.stale(now, 0.,2.)])
    return {"records":output,
            "parsed":iter_load_cell_samples({"data":[[1.,2.,3.],["bad",3.],[2.,float("nan")],[3.,4.]]})}


def diagnosis_recovery() -> dict[str, Any]:
    results: list[Any] = []
    for levels in ((70.,70.,70.),(150.,150.,150.),(10.,10.,10.),(70.,150.,70.),
                   (70.,250.,70.),(70.,70.)):
        d = FreeAirDiagnostic()
        d.begin(200.)
        d.capture(1.)
        for i in range(11):
            d.note(Sample(1.+i*.04,1000.))
        assert d.set_reference(1.,1.4,20.)
        for level in levels:
            d.capture(2.)
            for i in range(51):
                d.note(Sample(2.+i*.02,1000.+level))
            d.record_pulse(2.,3.)
        results.append([d.finish(expected_pulses=3,low_g=50.,high_g=100.),
                        d.limit_hit,[asdict(p) for p in d.pulses]])
    ref = ForceReference(500.,20.,4.,15.,.35,80.)
    recovery = Recovery()
    recovery.begin_incident()
    recovery.prepare()
    recovery.record_auto_attempt(first=True)
    recovery.start_verification(0.,60.)
    recovery.before_z=10.
    states=[]
    for t,g in ((1.,500.),(2.,1000.),(3.,510.),(40.,500.),(41.,520.)):
        ok=recovery.observe(ref.score(g),2,eventtime=t,max_gap_s=30.)
        states.append([ok,asdict(recovery)])
    ctl = FirstLayerZControl(enabled=True)
    z=[]
    for now in (0.,1.,11.,22.,33.,44.):
        step=ctl.recovery_step(first_layer_confirmed=True,now=now,max_total_mm=.06,pulse_means_g=[500.])
        if step is not None:
            ctl.record_adjustment(now)
        z.append([step,asdict(ctl)])
    original={"base_position":[0.,0.,.1,0.],"homing_position":[0.,0.,.1,0.],"last_position":[1.,2.,.3,5.]}
    return {"diagnoses":results,"recovery":states,"z":z,
            "shift":shifted_pause_state(original,.02),"original":original}


def persistence() -> dict[str, Any]:
    book=ToolForceBook(5,16,5)
    book.bins[0].windows.extend([500.]*5)
    book.runout.windows.extend([500.]*5)
    book.jam_streak=2
    book.jam_suspect=True
    payload=snapshot({-1:book},PROFILE)
    payload["saved_at"]="2026-01-01T00:00:00+00:00"
    cases: list[Any] = [payload, {}, {**payload,"version":2}, {**payload,"fingerprint":{}},
                        {**payload,"saved_at":"invalid"}]
    for mutation in ("nan","overflow","wrong_bins","bad_tool","bad_samples"):
        bad=deepcopy(payload)
        tools: Any=bad["tools"]
        if mutation=="nan":
            tools["-1"]["bins"][0][0]=float("nan")
        elif mutation=="overflow":
            tools["-1"]["bins"][0][0]=10**1000
        elif mutation=="wrong_bins":
            tools["-1"]["bins"].pop()
        elif mutation=="bad_tool":
            tools["+1"]=tools.pop("-1")
        else:
            tools["-1"]["runout"]=[True]
        cases.append(bad)
    results=[]
    for data in cases:
        loaded=decode(data,PROFILE,n_bins=5,history_n=16,min_learn_windows=5)
        results.append([loaded.state,loaded.reason,loaded.saved_at,
                        {str(t):state(b) for t,b in loaded.books.items()}])
    with TemporaryDirectory() as root:
        store=ModelStore(str(Path(root)/"model.json"),profile="PEEK")
        store.save_payload(payload)
        from_disk=json.loads(store.path.read_text())
        loaded=store.load(PROFILE,n_bins=5,history_n=16,min_learn_windows=5)
        assert loaded.state=="loaded"
        path=str(Path(root)/"z.json")
        owned=ZOwnership.load(path)
        owned.stage(.1,.12,.02)
        staged=ZOwnership.load(path).status()
        owned.commit(.12)
        committed=ZOwnership.load(path).status()
        owned.finish_job()
        owned.confirm_cleanup(.1,owned.cleanup_target(.12))
        cleaned=ZOwnership.load(path).status()
    return {"cases":results,"disk":from_disk,"z":[staged,committed,cleaned]}


def host_case(mode: str) -> dict[str, Any]:
    # Exercise the actual old/new control adapters against the same printer double.
    m: Any = FilamentForce.__new__(FilamentForce)
    m.reactor=Mock()
    m.reactor.monotonic.return_value=10.
    m.printer=Mock()
    stats=Mock()
    stats.get_status.return_value={"state":"printing","filename":"synthetic.gcode","info":{"current_layer":1}}
    m.printer.lookup_object.side_effect=lambda name,default=None: {"print_stats":stats}.get(name,default)
    m.gcode=Mock()
    m.gcode.get_mutex.return_value=nullcontext()
    actions: Any=MonitorActions.__new__(MonitorActions)
    actions.clear_pending()
    actions.printer,actions.reactor,actions.gcode=m.printer,m.reactor,m.gcode
    actions.extruder_target=lambda:400.
    actions.run_template_if_set=Mock()
    m.actions=actions
    m.first_layer=FirstLayerZControl()
    m.active_tool=0
    m._triggering=m._test_runout=m.suppress=False
    m._armed=m.enabled=True
    m._diag_generation=0
    m._incident_id=None
    m._incident_filename=""
    m._recovery=Recovery()
    m._pause_context=PauseContext()
    m._z_ownership=ZOwnership()
    m._last_e_speed=1.5
    m._live_e_speed=1.5
    m._live_e_at=10.
    m.poll_interval=.25
    m.diagnostic_max_sample_gap_s=.05
    m.diagnostic_enabled=m.diagnostic_auto=False
    m._diag=FreeAirDiagnostic()
    m._spike=SpikeCheck()
    m._cal=OhShitCal()
    m._window=EWindowAccumulator(8.,.1)
    m._first_layer_z_position=lambda:(.2,True)
    m._event_journal=EventJournal()
    m._event_journal.boot_id="replay"
    m.event_enabled=True
    m.sensor_name="load_cell_probe"
    m._force_ref_locked=True
    m._force_ref=1000.
    m.detection_length=8.
    m.oh_shit_force=4000.
    m._sample_health=SampleHealth()
    m.sensor_timeout_s=2.
    m._watchdog_started=0.
    m._baseline_wait_since=None
    m._protection_queued=False
    m._protection_queued_at=None
    m._protection_escalated=False
    m._event_journal.note(Sample(1.,1500.))
    m._event_journal.note(Sample(1.01,5300.))
    def run(script: str) -> None:
        if mode=="pause_exception" and script.startswith("FILAMENT_FORCE_PAUSE_ACTION"):
            raise RuntimeError("injected pause failure")
        if mode=="macro_exception" and script.startswith("FILAMENT_FORCE_JAM_ACTION"):
            raise RuntimeError("injected preparation failure")
        if script.startswith("FILAMENT_FORCE_PAUSE_ACTION"):
            stats.get_status.return_value={"state":"paused"}
    m.gcode.run_script_from_command.side_effect=run
    if mode=="watchdog":
        m._protection_watchdog(10.)
        callback=m.reactor.register_callback.call_args.args[0]
        callback(10.)
    elif mode=="runout":
        m._trip(TripKind.RUNOUT,"20g",source="band",force_g=20.)
    else:
        m._trip(TripKind.JAM,"1000g",source=mode if mode in ("hard","model_validation") else "band",force_g=1000.)
    events=m._event_journal.status()
    pause=m._pause_context.status()
    # UUID randomness only; compare ownership semantics, event_id and incident_id unchanged.
    if pause["pause_id"] is not None:
        pause["pause_id"]="pause-present"
    for event in events:
        if event.get("pause_id") is not None:
            event["pause_id"]="pause-present"
    return {"scripts":[list(c.args) for c in m.gcode.run_script_from_command.call_args_list],
            "shutdown":[list(c.args) for c in m.printer.invoke_shutdown.call_args_list],
            "pending":[actions.pending_recheck,actions.pending_reason,actions.pending_tool,actions.pending_target],
            "state":m._recovery.state.value,"failure":m._recovery.failure,
            "pause":pause,"events":events,"generation":m._diag_generation,
            "triggering":m._triggering}


def moonraker() -> dict[str, Any]:
    config=Mock()
    server=config.get_server.return_value
    api=server.lookup_component.return_value
    api.get_object_list=AsyncMock(return_value=["filament_force"])
    journal=EventJournal()
    journal.boot_id="a"*32
    for i in range(80):
        journal.note(Sample(1.+i*.01,500.+i))
    window=journal.trace(200.)
    first=journal.emit("jam_detected",window=window)
    second=journal.emit("jam_confirmed",incident_id=first["event_id"],window=journal.incident_window(first["event_id"]))
    api.subscribe_objects=AsyncMock(return_value={"filament_force":{"events":[second,first]}})
    bridge=FilamentForceEvents(config)
    asyncio.run(bridge._ready())
    callback=api.subscribe_objects.call_args.kwargs["callback"]
    callback({"filament_force":{"events":[first,second]}},1.)
    malformed=deepcopy(second)
    malformed["seq"]=True
    callback({"filament_force":{"events":[malformed,None]}},2.)
    bridge._disconnect()
    pause=journal.emit("pause",incident_id=first["event_id"])
    callback({"filament_force":{"events":[pause]}},3.)
    api.subscribe_objects.return_value={"filament_force":{"events":journal.status()}}
    asyncio.run(bridge._ready())
    new=EventJournal()
    new.boot_id="b"*32
    new.emit("sensor_fault",window=new.trace(None))
    bridge._status({"filament_force":{"events":new.status()}},4.)
    sends=[list(c.args) for c in server.send_event.call_args_list]
    assert len(sends)==4
    assert sends[0][1]["window"]==window
    assert sends[1][1]["incident_id"]==first["event_id"]
    assert len(KINDS) in (11, 12)
    return {"kinds":list(KINDS),"registrations":[list(c.args) for c in server.register_notification.call_args_list],
            "subscriptions":[list(c.args) for c in api.subscribe_objects.call_args_list],
            "sends":sends}


def run_case(case: str) -> Any:
    if case.startswith("detection-"):
        return detection(int(case.split("-")[1]))
    if case.startswith("host-"):
        return host_case(case[5:])
    return {"signal":signal,"diagnosis":diagnosis_recovery,"persistence":persistence,"moonraker":moonraker}[case]()


if __name__=="__main__":
    print(json.dumps(run_case(sys.argv[1]),sort_keys=True,allow_nan=False,separators=(",",":")))
