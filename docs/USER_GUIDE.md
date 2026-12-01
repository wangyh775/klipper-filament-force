# User guide

[简体中文](USER_GUIDE.zh-CN.md) | English · [Home](../README.md) · [Reference manual](CONFIGURATION.md)

Follow [install and upgrade](INSTALL.md) first. Start with base monitoring and add online correction or diagnosis after qualifying the relevant machine behavior.

![Start with base monitoring and add qualified optional stages](media/en/first-print-setup.svg)

## 1. Enable base monitoring

Load only `[filament_force]` and select your actual `sensor` and `extruder`. Confirm load-cell calibration, sample delivery and acceptable machine force. After loading the CFG, query status:

```gcode
FILAMENT_FORCE_QUERY
```

Check that the sensor is ready. An idle printer may be unarmed. Recheck during a supervised print after tare is locked. Start from the [complete base section](CONFIGURATION.md#filament_force).

## 2. Measure hot tare and wire PRINT_START

At printing temperature, with the nozzle clear, extrusion load released and motion settled, run:

```gcode
FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1
```

Write the signed force to `tare_reference_g`. For each print, run `FILAMENT_FORCE_TARE CONFIRM=1` after the final contact probe and the move to verified clearance, before the first positive E move. Preserve the machine's own heating, homing and safe probe sequence. Requalify the tare after changes that invalidate it, such as changing tools.

## 3. Learn from healthy printing

Supervise a normal print at representative E speeds. Check the current bin's window count, model state, `pending_validation` and save errors with `FILAMENT_FORCE_QUERY`. Restored references require live validation. Use a separate profile and requalify the reference when material, nozzle, temperature, PA or load-cell hardware changes. See [model options](CONFIGURATION.md#model-learning-and-storage).

## 4. Add optional stages as needed

| Feature | Setup |
|---|---|
| Early-layer Z correction | Verify one-based slicer layers and that positive correction increases clearance. Add the [Z section](CONFIGURATION.md#filament_force_z_adjust) with qualified step and cumulative limits. |
| Manual free-air diagnosis | Qualify parking, clearance, waste path and the entire queued extrusion. Add the [diagnostic section](CONFIGURATION.md#filament_force_diagnostic) with `auto: False`. |
| Automatic free-air diagnosis | Use a verified preparation macro to drain motion and acknowledge clearance, then set `auto: True`. |
| Automatic resume | Verify the machine's pause and resume actions first. Opt in with `auto_resume_enabled: True` and keep early-layer manual recovery. |

### Toolchanges and active filament checks

Bracket toolchanges with `FILAMENT_FORCE_SUPPRESS_BEGIN` and `FILAMENT_FORCE_SUPPRESS_END TOOL=<tool>` after a successful pickup. Omit `TOOL` after an empty park. Requalify tare after switching tools or clearing the old reference. Macro bodies are in the [reference manual](CONFIGURATION.md#g-code-macros). The active presence check moves E under supervised conditions, and a subsequent macro can read its result after the original template has expanded.

## 5. Handle a fault pause

Check source, protection, model trust and ownership in the console. Inspect the filament path, nozzle and sensing. For a configured second diagnosis, follow [parking and clearance](DIAGNOSTIC.md) before attempting it. After resolving the cause, use native `RESUME` for a normal pause and `FILAMENT_FORCE_RESUME` for a plugin-owned fault pause. Reconcile actual offsets at idle if the Z ledger is unresolved.

## Troubleshooting

| Symptom | Check |
|---|---|
| Startup or configuration query fails | Active include and section names, migration instructions, then Klippy and Moonraker logs. |
| Monitoring stays unarmed | Actual print state, sensor readiness, qualified tare, enable and suppression. |
| Repeated false triggers | Preserve source and windows. Check feed, temperature, PA, flow and speed bins before editing thresholds. |
| Diagnosis is refused | Fault-pause ownership, same tool and temperature, clearance, distance, and whether this incident already used its attempt. |
| Compatible diagnosis without resume | Explicit opt-in, layer, trusted speed reference, validated action, budgets and the Z ledger. |
| No Z correction | Homing, observed and queued layer, ceiling, cooldown and remaining budget. |
| Remote event is absent | Check local `filament_force.events`, subscription, retained history and consumer deduplication. See the [event protocol](EVENTS.md). |

## Advanced calibration and false alarms

Enable structured logs with `FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0` and preserve the relevant Klippy log. Resolve the cause before choosing whether to rebuild model history. Cold-extrusion calibration is optional and applies load to the machine. Supervise it only after qualifying the hardware, and see [command limits](CONFIGURATION.md#active-checks-tests-and-calibration).
