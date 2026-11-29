"""Fault injections at persistence and Z transaction boundaries (H4-H6)."""
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock
import json

import pytest

from filament_force.json_store import JsonStore
from filament_force.z_ownership import ZOwnership
from filament_force.first_layer import FirstLayerZControl
from filament_force.z_transaction import prepare_correction, stage_correction, commit_correction, reconcile_correction


def prepare():
    old = {"base_position": [0.,0.,.1,0.], "homing_position": [0.,0.,.1,0.],
           "last_position": [1.,2.,.3,5.]}
    updated, expected = prepare_correction(old, .02, position=lambda: (.3, True),
                                           limits=lambda: (0.,10.))
    return old, updated, expected


@pytest.mark.parametrize("point", ["write", "fsync", "replace"])
def test_atomic_failure_before_replace_preserves_existing_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, point: str,
) -> None:
    import filament_force.json_store as mod
    store = JsonStore(str(tmp_path/"model.json"))
    store.save_payload({"version":1,"samples":[500.]})
    original = store.path.read_bytes()
    fail = Mock(side_effect=OSError("injected "+point))
    if point == "write":
        monkeypatch.setattr(mod.json, "dump", fail)
    elif point == "fsync":
        monkeypatch.setattr(mod.os, "fsync", fail)
    else:
        monkeypatch.setattr(mod.os, "replace", fail)
    with pytest.raises(OSError):
        store.save_payload({"version":1,"samples":[999.]})
    assert store.path.read_bytes()==original
    assert json.loads(original)["samples"]==[500.]
    assert not list(tmp_path.glob(".filament_force_*.tmp"))


def test_stage_persistence_failure_does_not_change_pause_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    old,updated,expected=prepare()
    states={"PAUSE_STATE":old}
    owned=ZOwnership.load(str(tmp_path/"z.json"))
    assert owned._store is not None
    monkeypatch.setattr(owned._store,"save_payload",Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError):
        stage_correction(owned,states,old,updated,expected,.02,lambda:.1)
    assert states["PAUSE_STATE"] is old
    assert owned.cleanup_pending and owned.uncertain


def test_replaced_pause_state_refuses_stage_without_touching_ledger() -> None:
    old,updated,expected=prepare()
    replacement=deepcopy(old)
    states={"PAUSE_STATE":replacement}
    owned=ZOwnership()
    with pytest.raises(RuntimeError,match="pause state changed"):
        stage_correction(owned,states,old,updated,expected,.02,lambda:.1)
    assert states["PAUSE_STATE"] is replacement and owned.staged_step==0.


@pytest.mark.parametrize("observed",[None,.11,.5])
def test_ambiguous_z_origin_never_authorizes_rollback(
    observed: float | None,
) -> None:
    old,updated,expected=prepare()
    states={"PAUSE_STATE":old}
    owned=ZOwnership()
    ctl=FirstLayerZControl(enabled=True)
    stage_correction(owned,states,old,updated,expected,.02,lambda:.1)
    reconcile_correction(owned,ctl,states,old,updated,lambda:observed,lambda:2.)
    assert states["PAUSE_STATE"] is updated
    assert owned.cleanup_pending and owned.uncertain and owned.staged_step==.02
    assert ctl.adjustments==0


def test_z_commit_write_failure_remains_fail_closed_after_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    old,updated,expected=prepare()
    states={"PAUSE_STATE":old}
    path=str(tmp_path/"z.json")
    owned=ZOwnership.load(path)
    ctl=FirstLayerZControl(enabled=True)
    stage_correction(owned,states,old,updated,expected,.02,lambda:.1)
    assert owned._store is not None
    monkeypatch.setattr(owned._store,"save_payload",Mock(side_effect=OSError("commit disk failure")))
    with pytest.raises(OSError):
        commit_correction(owned,ctl,lambda:expected,lambda:2.)
    assert owned.cleanup_pending and owned.uncertain
    assert ctl.adjustments==0
    restarted=ZOwnership.load(path)
    assert restarted.cleanup_pending and restarted.uncertain and restarted.staged_step==.02
    with pytest.raises(ValueError):
        restarted.cleanup_target(expected)
