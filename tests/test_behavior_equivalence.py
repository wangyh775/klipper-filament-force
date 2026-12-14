"""Compare a pinned, real PR #6 checkout with the current runtime."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

BASELINE = "1437f0899b807af7c87bdb235d2a369d5d3e3acc"
ROOT = Path(__file__).resolve().parents[1]
PROBE = Path(__file__).with_name("replay_probe.py")


@pytest.fixture(scope="session")
def baseline_src(tmp_path_factory: pytest.TempPathFactory) -> Path:
    # GitHub CI uses fetch-depth: 0. A local source tarball may lack Git history.
    available = subprocess.run(["git","cat-file","-e",BASELINE+"^{commit}"],
                               cwd=ROOT, capture_output=True)
    if available.returncode:
        if os.environ.get("CI"):
            pytest.fail("Required behavior baseline missing: "+BASELINE)
        pytest.skip("Fetch the pinned PR #6 commit to enable differential replay")
    dst=tmp_path_factory.mktemp("ff-baseline")
    # Only committed source blobs from the pinned revision are extracted.
    files=subprocess.check_output(["git","ls-tree","-r","--name-only",BASELINE,"src"],
                                  cwd=ROOT,text=True).splitlines()
    for name in files:
        target=dst/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(subprocess.check_output(["git","show",BASELINE+":"+name],cwd=ROOT))
    return dst/"src"


def probe(src: Path, case: str) -> Any:
    env={**os.environ,"PYTHONPATH":str(src)}
    result=subprocess.run([sys.executable,str(PROBE),case],cwd=src,
                          env=env,capture_output=True,text=True,timeout=40,check=True)
    return json.loads(result.stdout)


@pytest.mark.parametrize("case",["detection-7","detection-42","detection-2026",
    "signal","diagnosis","persistence","moonraker","host-band","host-hard",
    "host-model_validation","host-runout","host-pause_exception",
    "host-macro_exception","host-watchdog"])
def test_pinned_baseline_replay(baseline_src: Path, case: str) -> None:
    before=probe(baseline_src,case)
    after=probe(ROOT/"src",case)
    if case == "moonraker":
        # E adds one notification. Assert the additive change explicitly,
        # then compare all legacy registrations, sends and subscriptions.
        assert set(after["kinds"]) - set(before["kinds"]) == {"diagnosis_force_limit"}
        after["kinds"].remove("diagnosis_force_limit")
        after["registrations"].remove(["filament_force_events:diagnosis_force_limit",
                                       "filament_force_diagnosis_force_limit"])
    # For long traces, compare per-step state so failures identify the window.
    if isinstance(before,dict) and isinstance(before.get("records"),list):
        assert len(before["records"])==len(after["records"])
        for i,(a,b) in enumerate(zip(before.pop("records"),after.pop("records"))):
            if case.startswith("detection-") and len(a) == 5 and a[1] == "high":
                # A confirmed directional HIGH resets the anomaly counter.
                # The old fallback also emitted HIGH for an unconfirmed mismatch.
                tool, _, state, pending, enabled = a
                confirmed = (enabled and state["high_band"] is not None
                             and state["high_band"]["kind"] == "high"
                             and state["jam_streak"] == 0)
                if not confirmed:
                    assert any(t == tool and idx in (-1, state["last_bin"]) and count <= -3
                               for t, idx, count in pending)
                    a[1] = None
            assert a==b, f"{case}: divergence at record {i}"
    assert before==after,case
