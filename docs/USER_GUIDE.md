# User guide

English | [简体中文](USER_GUIDE.zh-CN.md) · [Home](../README.md)

> Reference: integrated v0.2 (#6/#7); diagrams are schematic. Automatic diagnosis, resume and Z compensation are opt-in and have not been qualified on hardware.

## Commissioning

1. Verify load-cell calibration, hardware force capacity and independent interlocks. Configure the [hot tare](CONFIGURATION.md#hot-tare) in `PRINT_START` before a supervised print. Learn the relevant speed bins during healthy printing.
2. Check FILAMENT_FORCE_QUERY: enabled can be true while idle/unarmed. Inspect model_state, pending validation, bin window counts and save errors.
3. On JAM, inspect the print and pause state; park safely, then run diagnostic command only after clearance and a calibrated cap. Repair a persistent restriction before manual resume. Do not clear a model just to silence a fault.
4. Qualify diagnostic motion, same-temperature bounds, resume path and Z sign separately before enabling automatic actions.

## Commands

| G-code | Purpose |
|---|---|
| `FILAMENT_FORCE_QUERY` | Model and recovery status |
| `FILAMENT_FORCE_SET [ENABLE=0/1]` | Runtime options; see configuration |
| `FILAMENT_FORCE_RESET [TOOL=n]` | Clear history; checkpoint |
| `FILAMENT_FORCE_CAL_OH_SHIT [MAX_TEMP=50] [EXTRUDE=8] [SPEED=2] [MARGIN=0.5] [APPLY=1]` | Cold push calibration: supervised only |
| `FILAMENT_FORCE_TEST_RUNOUT RETRACT=<mm> TEMP=<C>` | Supervised runout test |
| `FILAMENT_FORCE_CHECK_SPIKE` | Presence check; not continuous jam detection |
| `FILAMENT_FORCE_DIAGNOSE CLEARANCE=1 [RECOVER=1]` | Free-air test; default no auto resume |
| `FILAMENT_FORCE_DIAG_READY CLEARANCE=1` | Safe-park acknowledgment within preparation |
| `FILAMENT_FORCE_PAUSE` | Request module-owned fault pause |
| `FILAMENT_FORCE_Z_ACK CONFIRM=1` | Acknowledge physically reconciled Z ledger at idle; no motion |
| `FILAMENT_FORCE_RESUME [VELOCITY=v]` | Fault recovery |
| `FILAMENT_FORCE_SET_TOOL TOOL=n` | Active tool |
| `FILAMENT_FORCE_SUPPRESS ENABLE=0/1` | Suppress during tool change |
| `FILAMENT_FORCE_SUPPRESS_BEGIN / END [TOOL=n]` | Example toolchange macros |

Cold calibration intentionally pushes against a cold nozzle and bypasses thermal extrusion gating; it can damage filament, load cell or drive. Use only with known safe loads and supervision, never during printing. Do not treat APPLY=0 as motion-free. SAVE_CONFIG persists an accepted threshold. Active presence check uses retract/deretract peak; evaluate result in a later Jinja macro, not the same pre-rendered template.

## Advanced calibration and false alarms

Cold calibration is optional, not a commissioning requirement. It disables normal cold-extrusion gating and bypasses regular absolute-force detection during the calibration routine. APPLY=0 still moves the extruder. The calculated threshold is peak × MARGIN and is accepted only if both peak and suggestion exceed the current threshold; it cannot lower the threshold. Do not run it on an unqualified drive, load cell or high-temperature hotend. Prefer an independently established safe force limit; validate on a supervised healthy print. If a fault looks false, preserve logs and model, inspect PA/flow/temperature/feed path and diagnose. Use RESET only for a confirmed invalid reference after resolving mechanical causes, and relearn supervised. Do not automatically RESET then RESUME.

## Deployment profiles

| Profile | Z section | Diagnostic section | `auto` | `auto_resume_enabled` |
|---|---|---|---|---|
| Base detection | absent | absent | — | — |
| Supervised free-air diagnosis | absent | present | False | False |
| Automatic free-air diagnosis | absent | present | True | False |
| Online correction in the first N layers | present | optional | as qualified | as qualified |
| Verified diagnosis with automatic resume | optional | present | True | True |

The [full-feature example](../filament_force.cfg) enables both optional stages and automatic resume. For initial commissioning, start with the base section, then add only the sections you have qualified. A diagnosis still requires an owned pause and explicit clearance. Automatic resume also requires a validated recovery action and the runtime verification gates. See the [configuration reference](CONFIGURATION.md).

## Existing toolchanger and manual resume integration

## Toolchanger

Call two hooks from your park and pickup macros. The extra does not patch
them.

- `FILAMENT_FORCE_SUPPRESS_BEGIN` before park or pickup motion (stops scoring)
- `FILAMENT_FORCE_SUPPRESS_END TOOL={t}` after a successful pickup (records the tool, scoring on)
- `FILAMENT_FORCE_SUPPRESS_END` with no `TOOL` after a park that leaves the head empty

A single-tool printer can ignore this.

### INDX

In `CHANGE_TOOL`, inside `{% if act != t %}`, before `PARK_TOOL` /
`_PICKUP_TOOL`:

```gcode
FILAMENT_FORCE_SUPPRESS_BEGIN
```

Last line of `_RECORD_TOOLCHANGE`:

```gcode
FILAMENT_FORCE_SUPPRESS_END TOOL={t}
```

Standalone `PARK_TOOL` (calibration, `TC_CYCLE_ALL`) also needs a begin and
an end. Put `FILAMENT_FORCE_SUPPRESS_BEGIN` at the start of `PARK_TOOL` (nested begin from
`CHANGE_TOOL` is fine). Do not put `FILAMENT_FORCE_SUPPRESS_END` inside `PARK_TOOL` -
`CHANGE_TOOL` would then score the pickup latch. After those standalone
parks:

```gcode
PARK_TOOL
FILAMENT_FORCE_SUPPRESS_END
```

## Resume

Use native RESUME for ordinary pauses. Resolve the cause of an acknowledged module-owned fault before calling FILAMENT_FORCE_RESUME. The underlying resume hook must not call the lifecycle command recursively. See [pause/resume](RECOVERY.md).

Presence-test overrides: SPIKE_G, RETRACT, EXTRA_PRIME, FEEDRATE (mm/s); default retract 3 mm and prime 3.2 mm. Inspect last_probe_spike and last_probe_delta_g in a later macro. Do not perform during normal printing. RESET is refused while a fault is pending; otherwise clears selected/all history and queues a checkpoint. See [model](FORCE_MODEL.md) and [recovery](RECOVERY.md).
