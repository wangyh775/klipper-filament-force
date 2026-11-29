# Testing

English | [简体中文](TESTING.zh-CN.md) · [Home](../README.md)

> Reference: integrated v0.2 (#6/#7); diagrams are schematic. Automatic diagnosis, resume and Z compensation are opt-in and have not been qualified on hardware.

## Automated checks

```sh
uv sync
uv run pytest
uv run ty check src tests
```

Existing tests cover pure force windows, restored references, model persistence, free-air pulses, action registration, pause acknowledgement, recovery helpers and event journal. Passing unit tests is not proof of real motion safety. No full live printer-to-Hermes acceptance claimed.

## Hardware acceptance (record actual measurements)

| Test | Pass criterion |
|---|---|
| Baseline and healthy printing | No false trips under representative speed/PA/temperature; validated models |
| Statistical / hard detection | Both pause; capture source and trace without exceeding hardware limits (use safe simulated input where possible) |
| Manual diagnosis | Verified park, safe cap, correct nominal E speed and pulse length; low/mixed/limit stays paused |
| Non-first recovery | Normal diagnosis; correct resume path; healthy windows and bounded retry |
| First-layer correction | Positive gap confirmed physically; PAUSE_STATE restoration, cumulative limit and cleanup |
| Failure/cancel/restart | No stale callback or unintended resume; check owned offset |
| Remote bridge | One source event per ID in SQLite; matching payload; lifecycle events separate; reconnect and Hermes delivery |

Run tests in stages, keep automatic features disabled until relevant checks pass. Never intentionally overload a high-temperature system for a test. Record firmware SHA, plugin SHA, configuration, material, temperatures, force cap and outcomes. Outstanding: queued motion cancellation, full ADC archive, hardware acceptance.

## Differential regression and fault injection

Pinned baseline 1437f0899b807af7c87bdb235d2a369d5d3e3acc (#6). CI requires full history; local archives without the revision explicitly skip the differential test. Run:

```sh
uv run pytest tests/test_behavior_equivalence.py -v
```

Each actual source revision runs in a separate process; normalize timestamps and UUIDs, compare force values, histories, decisions, state, command order and event payloads. Three seeds each run 105 initial observations + 1000 mixed inputs, plus 400 synthetic E segments; cover restores, invalid inputs, skip/freeze, time gaps, reset, snapshots, mocked pause/diagnosis, Z ledger and Moonraker. Fault injections cover sample gaps, stale watchdog/diagnostic callbacks, event mutation/exception, missing pulse edges, over-limit priority, write/fsync/replace failures and ambiguous Z state. Strict xfail is not a passed safety test. Explicit differences: 6b20adb and ed949eb fix generation ownership of protection and diagnostic stop requests. Thresholds and normal behavior unchanged.

218 tests (14 differential scenarios) passed on integrated v0.2; synthetic inputs and mocked host are not measured PEEK data or end-to-end live recovery. Shared-host coupling, actual scheduling, ADC delivery, queued motion and physical Z behavior remain hardware/architecture qualification tasks.
