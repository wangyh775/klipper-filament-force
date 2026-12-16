# User guide

[简体中文](USER_GUIDE.zh-CN.md) | English · [Home](../README.md) · [Reference manual](CONFIGURATION.md)

This guide takes you from base configuration to your first monitored print. It also covers print G-code, console checks, fault handling and the optional stages.

![Start with base monitoring, tare and a healthy print before adding optional stages](media/en/first-print-setup.svg)

## What it does

The extra measures extrusion load with a calibrated load cell. It checks for sustained absolute overload and repeated high force relative to similar feed rates. Repeated low load can indicate runout or lost feed. Confirmed evidence can request a fault pause so the print does not continue in a bad feed condition.

Base monitoring uses qualified samples and normal print windows to learn statistical references. Optional **early-layer online Z correction** attempts a bounded lift during the first layers. Optional **free-air diagnosis** rechecks resistance in one bounded extrusion after a fault pause and clearance acknowledgement. Automatic resume is a separate permission. See [base detection](JAM_DETECTION.md) for the decision rules.

## Configure it for the first time

1. Complete [installation](INSTALL.md) using the actual Klipper/Kalico checkout and printer config directory.
2. Identify the calibrated force object and the extruder. A typical single-extruder setup uses `load_cell_probe` and `extruder`. Use your machine's names.
3. Load only the base section for the first print. The installer copies the basic profile. The block below shows key fields only. Merge it into an existing machine CFG with one definition of the section and retain qualified machine-specific settings.

```ini
# filament_force.cfg
[filament_force]
sensor: load_cell_probe
extruder: extruder
continuous_detection: True
model_learning: False
sigma_jam: False
runout_detection: False
model_persistence: False
model_profile: default
# tare_reference_g: <signed force reading from the next step>
```

Include the file from the active `printer.cfg`:

```ini
[include filament_force.cfg]
```

Restart Klipper at idle. In Mainsail or Fluidd, run `FILAMENT_FORCE_QUERY` and check that sensing is ready. `armed=no` is expected at idle. For the complete option list, see the [base configuration reference](CONFIGURATION.md#filament_force).

Before printing, verify the machine-specific `oh_shit_force` using [Quick start step 3.1](../README.md#quick-start); the 4000 gf default is not a universal calibrated limit.

## Hot tare and print G-code

### Measure the machine reference

Reach stable printing temperature with the nozzle safely clear, the extrusion mechanism unloaded and motion settled. Run:

```gcode
FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1
```

Enter the result, including its sign, as `tare_reference_g`. Save the CFG and restart. Requalify the reference and profile after changes that affect load or calibration.

### Capture tare for each print

Preflight subscribes temporarily and drops the callback on the next batch after it ends. Run `FILAMENT_FORCE_TARE CONFIRM=1` after homing, meshing and lifting the nozzle, before positive extrusion. Only a successful tare starts continuous monitoring and stale-stream protection. `CHECK=1` only measures. Pause/resume preserves the tare. Completion, cancellation and print errors stop monitoring automatically.

Add `FILAMENT_FORCE_PREFLIGHT` before the first heater wait or move in `PRINT_START`. It requires new samples and aborts startup if none arrive. Keep the hot tare below. Kalico needs a total before current layer updates. Preflight reads the OrcaSlicer virtual SD header when available. For other formats, send `SET_PRINT_STATS_INFO TOTAL_LAYER=<actual count>` first.

Find the `PRINT_START` or equivalent start macro used by your slicer. Insert the two lines below after the final contact probe and a move to verified clearance, before the prime line or any other positive E move.

```gcode
M400
FILAMENT_FORCE_TARE CONFIRM=1
```

The sequence is **stable hotend → homing and final contact probe → verified clearance → tare → positive extrusion**. Keep your machine's own heating, probing, cleaning and clearance logic. The two commands wait for motion and capture the current tare.

Keep one-based layer reports from the slicer. If the setup already calls `SET_PRINT_STATS_INFO`, check the values it sends. A manual slicer template uses the slicer's actual layer variable in place of the placeholder:

```gcode
SET_PRINT_STATS_INFO CURRENT_LAYER=<one-based-layer>
```

The basic profile disables learning, statistical jam and runout trips. History counts stay at zero. When enabled, learning defaults to layer 2. Layer reporting is also used by early-layer correction.

## Supervise a healthy print and inspect the model

Start a short test from an uploaded file with a normal material and representative E feed rates. Send `PAUSE` while supervising the print, confirm the job pauses, then send `RESUME` and check that it continues from the saved position. During the print, inspect:

```gcode
FILAMENT_FORCE_QUERY
```

| Field | What to look for |
|---|---|
| Sensor and arming | `sensor=…:ready` indicates a usable stream. With an active print and valid tare, check for `armed=yes`. |
| Learning-window counts | Check counts in the current speed bin and that the reported layer is eligible for learning. |
| Restored reference | A saved reference waits for validation by live print windows after restart. |
| Save and fault status | If there is a persistence or protection fault, preserve the logs and the existing model first. |

For temporary detail:

```gcode
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=0
```

SET changes runtime settings. To retain a qualified value, write it into the CFG. Use separate `model_profile` values for different materials, nozzles or processes. Reset the current history only after confirming that the reference is invalid, then requalify tare and learn again.

## Handle pauses and faults

| Situation | Action |
|---|---|
| Normal pause | After attending to the print, use native `RESUME`. |
| Confirmed plugin-owned jam or runout pause | Check `FILAMENT_FORCE_QUERY`, wait for automatic recovery to finish and resolve the fault. If still paused, use the UI Resume button or `RESUME`. `FILAMENT_FORCE_RESUME` remains available. Both check the job tare, active tool and sample freshness before motion. |
| Request a plugin-owned manual pause | During an active print without an existing fault, use `FILAMENT_FORCE_PAUSE`. Use the plugin recovery command after resolving it. |
| Unresolved Z ledger | Reconcile actual coordinates and offset while idle. Acknowledge with `FILAMENT_FORCE_Z_ACK CONFIRM=1` after checking. |

See the [command reference](CONFIGURATION.md#command-reference) for syntax, options and macro contracts.

## Enable optional stages individually

### Early-layer online Z correction

Verify one-based layer reports, homing and that a positive offset increases clearance. Add `[filament_force_z_adjust]` after qualifying an appropriate step and cumulative limit. The example shows fixed-step syntax. Verify the values for your machine.

```ini
[filament_force_z_adjust]
z_adjust_first_layers: 1
z_adjust_statistical_strategy: fixed
first_layer_z_max_height: 0.60
first_layer_z_step: 0.05
first_layer_z_max_total: 0.15
first_layer_z_max_adjustments: 3
```

The height ceiling applies to current G-code Z. The step and cumulative limit apply to the offsets owned by the plugin. `force_error` additionally requires the measured force-to-gap slope. See [online Z correction](Z_ADJUSTMENT.md).

### Start with manual free-air diagnosis

Qualify safe parking and a waste path, then determine a safe distance for the **whole** queued extrusion. Add `[filament_force_diagnostic]`, set the measured `extrusion_distance` and start with `auto: False` and `auto_resume_enabled: False`.

After a confirmed fault pause, safe parking and drained motion, manually diagnose only with verified clearance:

```gcode
FILAMENT_FORCE_DIAGNOSE CLEARANCE=1
```

Read the result before resolving the fault and resuming. To enable automatic initiation later, set `auto: True`. In your qualified `FILAMENT_FORCE_JAM_ACTION`, finish parking, wait with `M400` and verify clearance before calling `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`. Assess `auto_resume_enabled` separately with the actual resume path. Pending extrusion can still run after a high-force result, so qualify the entire move. See [free-air diagnosis](DIAGNOSTIC.md).

### Toolchanges and active presence checks

Before parking or pickup, call `FILAMENT_FORCE_SUPPRESS_BEGIN`. After a successful pickup call `FILAMENT_FORCE_SUPPRESS_END TOOL=<n>`. After an empty park call END without a tool. Qualify tare again for the current tool.

An operator can run `FILAMENT_FORCE_CHECK_SPIKE` to retract and prime while monitoring the force change. It moves E. Verify temperature, clearance and waste handling first. Read the result from a subsequent macro because Klipper expands the current template before the motion executes.

## Troubleshooting

| Symptom | Check |
|---|---|
| Command is missing or startup fails | Active include, section names and Klippy log. If the UI is stuck, check Moonraker too. |
| Monitoring stays unarmed during printing | Sensor, valid tare, print state, enable and toolchange suppression. |
| Model does not mature | Reported layer, speed-bin counts, usable travel per window and sample quality. Start with healthy print evidence. |
| Repeated false trips | Preserve source and windows. Check feed, temperature, PA, flow and speed bins before tuning. |
| Diagnosis is refused | Pause ownership, same tool and temperature, clearance, distance and whether this incident already used its attempt. |
| Compatible diagnosis stays paused | Resume permission, layer, trusted speed reference, verified action, budgets and ledger. |
| No Z correction | Homing, observed layer, ceiling, remaining budgets, cooldown and destination limits. |
| Remote events are absent | Check local `filament_force.events`, subscription, retained history and consumer deduplication. See the [event protocol](EVENTS.md). |

## Advanced calibration and false alarms

Cold-extrusion force calibration applies substantial load. It is optional and requires qualified hardware and direct supervision. Resolve the fault or sensing problem before resetting the model or changing its threshold. See [calibration commands](CONFIGURATION.md#active-checks-tests-and-calibration).

<a id="tare-errors"></a>

## Tare troubleshooting

| Console message | What to check |
|---|---|
| `configure tare_reference_g from a known unloaded hot CHECK=1` | The reference is missing before sampling begins. Follow [Quick start step 3](../README.md#quick-start). Check that the correct file is included, the line is uncommented and Klipper was restarted after saving. |
| `wait for stable printing temperature` | Both commands require a positive target, permission to extrude and a measured temperature within 10 °C of target. Residual heat with the heater off does not qualify. |
| `unstable or incomplete tare samples` | Wait for motion and vibration to settle. Check sample continuity and the force span against `baseline_max_span_g`. |
| `force outside the calibrated unloaded tare range` | Check for nozzle contact, residual filament pressure and mounting changes. Verify the mechanism is unloaded before measuring again to avoid zeroing a sustained load. |

`tare_reference_tolerance_g` limits the difference between the sample mean and the reference. `baseline_max_span_g` limits the peak-to-peak variation within one window. A steady external load can pass the span check, so both checks matter.

## Supervised recovery after an early false alarm

After an owned jam pause with a known layer, verify normal flow and enter these commands separately. The first command does not move the printer.

```gcode
FILAMENT_FORCE_IGNORE_JAM UNTIL_LAYER=1
RESUME
```

Use only under supervision after checking extrusion. This example skips layer 1 only and restores configured detection on layer 2. UNTIL_LAYER accepts 1 through 3 inclusive. With 3, detection resumes on layer 4. For this job and tool, both absolute and statistical jam detection are disabled, even during sustained overload. Sensor protection and runout settings are unchanged.

Learning and model validation retain their normal rules. With model_learning=True and learn_from_layer=2, eligible windows can train the model from layer 2 even during an exemption. Ensure the slicer keeps reporting layers. If the reported layer stalls, cancel with FILAMENT_FORCE_IGNORE_JAM UNTIL_LAYER=0. Missing or regressing layer marks and job reset clear the exemption. FILAMENT_FORCE_QUERY reports ignore_jam_until_layer.
