# filament_force reference manual

[简体中文](CONFIGURATION.zh-CN.md) | English · [Home](../README.md)

Find a complete INI block for each stage, followed by option definitions. The same page defines the G-code macros and control commands.

- [Base detection](#filament_force)
- [Online Z correction](#filament_force_z_adjust)
- [Free-air diagnosis and resume](#filament_force_diagnostic)
- [Inline actions](#filament_force_gcode)
- [G-code macros](#g-code-macros)
- [Command reference](#command-reference)

Include the [base configuration](../filament_force.cfg) first. Add [Z adjustment](../filament_force_z_adjust.cfg) and [free-air diagnosis](../filament_force_diagnostic.cfg) independently. Automatic diagnosis and resume are off in the diagnostic file. Values labeled as measured are machine-specific. Force uses calibrated gram-force equivalents (gf), and E distance and speed describe filament feed.

## [filament_force]

The base section is sufficient for detection. Set the measured tare before printing and qualify the absolute-force limit on your machine.

```ini
[filament_force]
# Calibrated load-cell object; verify firmware streaming interface.
sensor: load_cell_probe
# Extruder object used for commanded E position and heater.
extruder: extruder
# Initial enable state; idle is not armed.
continuous_detection: True

# Measured hot unloaded reference, required to lock tare.
# tare_reference_g: <measured signed gf>
# Hot tare capture duration.
tare_duration: 1.0
# Maximum offset from the unloaded reference.
tare_reference_tolerance_g: 100.0
# Maximum baseline sample range.
baseline_max_span_g: 100.0
# Force-calibration dwell input and model fingerprint.
baseline_time: 0.15

# Absolute force limit; validate safe value on hardware; avoid duplicate SAVE_CONFIG key.
# oh_shit_force: 4000.0
# Continuous qualified hard-force exceedance duration.
jam_dwell_s: 0.15
# Enable statistical HIGH trip; hard threshold remains independent.
model_learning: True
sigma_jam: True
runout_detection: True
# Statistical scoring strategy.
statistical_strategy: statistical_force
# Multiplier for upper statistical band.
high_sigma: 4.0
# Absolute standard-deviation floor and minimum mean for LOW.
min_delta_g: 15.0
# Consecutive eligible abnormal windows before trip.
confirm_windows: 3
# Expire confirmation evidence across long gaps or reversed time.
confirm_max_gap_s: 30.0
# Consecutive healthy windows clearing suspect flag.
recover_windows: 2

# Forward filament travel per evaluation window, not XY distance.
detection_length: 7.0
# Moving mean force interval.
rolling_window: 0.05
# Minimum forward E speed to score.
min_e_speed: 0.5
# Host polling of E position.
poll_interval_ms: 250
# Idle gap clearing partial window.
idle_reset_s: 0.3
# Minimum duration for first window after idle; short beads skip both scoring and learning.
min_learn_s: 1.5
# Minimum samples in a qualified window.
window_min_samples: 5
# Max intersample gap; also breaks hard-force dwell evidence.
window_max_sample_gap_s: 0.05
# Maximum accepted sample age relative to estimated MCU print time.
sample_max_age_s: 1.0
# Stale stream watchdog; protection pause/escalation.
sensor_timeout_s: 2.0
protection_pause_timeout_s: 2.0

# Interior E-speed boundaries; five bins by default.
speed_bins: 1.0, 2.0, 4.0, 7.0
# Rolling sample capacity per bin/global reference; must be at least min_learn_windows for maturity.
history_n: 16
# Samples needed for reference maturity; not layer count.
min_learn_windows: 5
# First layer accepted for model learning.
learn_from_layer: 2
# Persist healthy statistical windows.
model_persistence: True
# Base filename; non-default profile adds hash.
model_file: ~/printer_data/config/filament_force_model.json
# Change on sensor mount, calibration, material or process changes; separate file.
model_profile: default
# Periodic checkpoint; learning maturity and job-end also save.
model_save_interval: 60.0

# Relative LOW threshold cap.
drop_ratio: 0.35
# Absolute LOW threshold cap.
runout_max_level_g: 80.0
# Active presence-test retract distance.
probe_retract_mm: 3.0
# Extra prime distance after retract.
probe_extra_prime_mm: 0.2
# Minimum force excursion for presence test.
probe_spike_g: 50.0
# E speed for presence test; converted to G-code F in mm/min.
probe_feedrate: 30.0

# Detailed structured window/skip/validation logs to klippy.log only.
debug_log: False
# Suppress routine console notices, not safety trips/save failures.
quiet: False
# Enable native Klippy events and status journal.
event_enabled: True
# Pre-event force trace retention duration.
event_window_s: 30.0
# Maximum returned force envelope points.
event_max_points: 512
# Separate coordinate ledger; never discard unresolved ownership.
z_ownership_file: ~/printer_data/config/filament_force_z_ownership.json
```

### Device and startup

- `sensor` Calibrated load-cell object; verify firmware streaming interface. Default `load_cell_probe`. Units and limits: object.
- `extruder` Extruder object used for commanded E position and heater. Default `extruder`. Units and limits: object.
- `continuous_detection` Initial enable state; idle is not armed. Default `True`. Units and limits: bool.

### Hot tare

- `tare_reference_g` Measured hot unloaded reference, required to lock tare. Default unset. Units and limits: gf; signed.
- `tare_duration` Hot tare capture duration. Default `1.0`. Units and limits: s; >0, ≤5.
- `tare_reference_tolerance_g` Maximum offset from the unloaded reference. Default `100.0`. Units and limits: gf; >0.
- `baseline_max_span_g` Maximum baseline sample range. Default `100.0`. Units and limits: g; >0.
- `baseline_time` Force-calibration dwell input and model fingerprint. Default `0.15`. Units and limits: s; >0.

At printing temperature with the unloaded nozzle clear and motion settled, run `FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1` and record the signed force. At each print start, capture and lock tare after the final contact probe and before positive E. See the [user guide](USER_GUIDE.md).

### First jam detection

- `oh_shit_force` Absolute force limit; validate safe value on hardware; avoid duplicate SAVE_CONFIG key. Default `4000.0`. Units and limits: g; >0.
- `jam_dwell_s` Continuous qualified hard-force exceedance duration. Default `0.15`. Units and limits: s; >0.
- `model_learning` controls updates to speed and global histories. Default `True`. Existing references can still be scored. To start without restored references, also disable `model_persistence` and restart.
- `runout_detection` controls statistical LOW trips. Default `True`. Low force still informs learning and recovery quality checks.
- `sigma_jam` Enable statistical HIGH trip; hard threshold remains independent. Default `True`. Units and limits: bool.
- `statistical_strategy` Statistical scoring strategy. Default `statistical_force`. Units and limits: detector name.
- `high_sigma` Multiplier for upper statistical band. Default `4.0`. Units and limits: ratio; >0.
- `min_delta_g` Absolute standard-deviation floor and minimum mean for LOW. Default `15.0`. Units and limits: g; >0.
- `confirm_windows` Consecutive eligible abnormal windows before trip. Default `3`. Units and limits: count; ≥1.
- `confirm_max_gap_s` Expire confirmation evidence across long gaps or reversed time. Default `30.0`. Units and limits: s; >0.
- `recover_windows` Consecutive healthy windows clearing suspect flag. Default `2`. Units and limits: count; ≥1.

Hard-force dwell and statistical HIGH are parallel paths. See [base detection](JAM_DETECTION.md) for windows, thresholds and model eligibility.

### Sampling and detection windows

- `detection_length` Forward filament travel per evaluation window, not XY distance. Default `7.0`. Units and limits: mm; >0.
- `rolling_window` Moving mean force interval. Default `0.05`. Units and limits: s; >0.
- `min_e_speed` Minimum forward E speed to score. Default `0.5`. Units and limits: mm/s; >0.
- `poll_interval_ms` Host polling of E position. Default `250`. Units and limits: ms; 50–2000.
- `idle_reset_s` Idle gap clearing partial window. Default `0.3`. Units and limits: s; >0.
- `min_learn_s` Minimum duration for first window after idle; short beads skip both scoring and learning. Default `1.5`. Units and limits: s; ≥0.
- `window_min_samples` Minimum samples in a qualified window. Default `5`. Units and limits: count; ≥2.
- `window_max_sample_gap_s` Max intersample gap; also breaks hard-force dwell evidence. Default `0.05`. Units and limits: s; >0.
- `sample_max_age_s` Maximum accepted sample age relative to estimated MCU print time. Default `1.0`. Units and limits: s; >0.
- `protection_pause_timeout_s` sets the positive deadline in seconds after requesting a protective pause. Defaults to `sensor_timeout_s`.
- `sensor_timeout_s` Stale stream watchdog; protection pause/escalation. Default `2.0`. Units and limits: s; >0.

### Model learning and storage

- `speed_bins` Interior E-speed boundaries; five bins by default. Default `1.0, 2.0, 4.0, 7.0`. Units and limits: mm/s; strictly increasing >0.
- `history_n` Rolling sample capacity per bin/global reference; must be at least min_learn_windows for maturity. Default `16`. Units and limits: count; ≥5.
- `min_learn_windows` Samples needed for reference maturity; not layer count. Default `5`. Units and limits: count; ≥2.
- `learn_from_layer` First layer accepted for model learning. Default `2`. Units and limits: layer; ≥1.
- `model_persistence` Persist healthy statistical windows. Default `True`. Units and limits: bool.
- `model_file` Base filename; non-default profile adds hash. Default `~/printer_data/config/filament_force_model.json`. Units and limits: path.
- `model_profile` Change on sensor mount, calibration, material or process changes; separate file. Default `default`. Units and limits: string.
- `model_save_interval` Periodic checkpoint; learning maturity and job-end also save. Default `60.0`. Units and limits: s; >0.

Use a separate profile when the material, nozzle, temperature, PA or load-cell installation changes. A restored reference is validated in live printing.

### Runout and active presence check

- `drop_ratio` Relative LOW threshold cap. Default `0.35`. Units and limits: ratio; 0–1.
- `runout_max_level_g` Absolute LOW threshold cap. Default `80.0`. Units and limits: g; ≥0.
- `probe_retract_mm` Active presence-test retract distance. Default `3.0`. Units and limits: mm; >0.
- `probe_extra_prime_mm` Extra prime distance after retract. Default `0.2`. Units and limits: mm; ≥0.
- `probe_spike_g` Minimum force excursion for presence test. Default `50.0`. Units and limits: g; >0.
- `probe_feedrate` E speed for presence test; converted to G-code F in mm/min. Default `30.0`. Units and limits: mm/s; >0.

### Logs, events and Z ledger

- `debug_log` Detailed structured window/skip/validation logs to klippy.log only. Default `False`. Units and limits: bool.
- `quiet` Suppress routine console notices, not safety trips/save failures. Default `False`. Units and limits: bool.
- `event_enabled` Enable native Klippy events and status journal. Default `True`. Units and limits: bool.
- `event_window_s` Pre-event force trace retention duration. Default `30.0`. Units and limits: s; 1–60.
- `event_max_points` Maximum returned force envelope points. Default `512`. Units and limits: count; 16–2048.
- `z_ownership_file` Separate coordinate ledger; never discard unresolved ownership. Default `~/printer_data/config/filament_force_z_ownership.json`. Units and limits: path.

## [filament_force_z_adjust]

Adding the section enables early-layer online correction. Verify one-based layer reporting and that positive Z correction increases clearance first. The example uses the fixed strategy and a 0.60 mm trigger ceiling.

```ini
[filament_force_z_adjust]
# Eligible layers starting at layer 1.
z_adjust_first_layers: 1
# Optional extra G-code Z ceiling.
first_layer_z_max_height: 0.60
# Positive fixed step.
first_layer_z_step: 0.05
# Total compensation budget.
first_layer_z_max_total: 0.15
# Maximum corrections per job.
first_layer_z_max_adjustments: 3
# Minimum interval between corrections.
first_layer_z_cooldown_s: 10.0
# Statistical HIGH step selection. Absolute force uses the fixed step.
z_adjust_statistical_strategy: fixed
# Measured force-to-gap slope, required for force_error.
# z_adjust_force_slope_g_per_mm: <measured slope>
```

- `z_adjust_first_layers` Eligible layers starting at layer 1. Default `1`. Units and limits: layers; ≥1.
- `first_layer_z_max_height` Optional extra G-code Z ceiling. Default unset. Units and limits: mm; finite, >0.
- `first_layer_z_step` Positive fixed step. Default `0.05`. Units and limits: mm; >0 and ≤0.05.
- `first_layer_z_max_total` Total compensation budget. Default `0.15`. Units and limits: mm; >0 and ≤0.2.
- `first_layer_z_max_adjustments` Maximum corrections per job. Default `3`. Units and limits: count; 1–10.
- `first_layer_z_cooldown_s` Minimum interval between corrections. Default `10.0`. Units and limits: s; ≥0.
- `z_adjust_statistical_strategy` Statistical HIGH step selection. Absolute force uses the fixed step. Default `force_error`. Units and limits: `force_error` or `fixed`.
- `z_adjust_force_slope_g_per_mm` Measured force-to-gap slope, required for `force_error`. Default unset. Units and limits: gf/mm; finite, >0.

### How the limits relate

The trigger ceiling limits current G-code Z. The fixed step describes one adjustment, and the cumulative limit bounds the total owned correction. A force-error strategy requires the measured slope. Verification uses the base detector's healthy window count. See [online Z correction](Z_ADJUSTMENT.md).

## [filament_force_diagnostic]

Adding the section enables diagnosis after an owned fault pause. The example explicitly enables automatic diagnosis and recovery. Verify clearance and the worst-case queued extrusion. The distance must cover `detection_length × max(confirm_windows, healthy_windows)` plus any required allowance. The example's 24 mm illustrates a value, and ordinary PAUSE cannot reliably cancel queued G1 motion.

```ini
[filament_force_diagnostic]
# Qualified distance of the single native G1.
extrusion_distance: 24.0
# Start diagnosis after verified clearance.
auto: True
# Match the fault speed up to the configured speed.
match_speed: False
# E-axis feed rate.
speed: 3.0
# Maximum evidence duration.
timeout: 60.0
# Required healthy diagnosis windows.
healthy_windows: 3

# Independently opt in to automatic resume after verified diagnosis.
auto_resume_enabled: True
# Initial layers that require manual recovery. With both features active, cover at least z_adjust_first_layers.
manual_recovery_layers: 1
# Consecutive automatic retry budget.
auto_resume_max_attempts: 2
# Total automatic retries per job.
auto_resume_job_max_attempts: 10
# Healthy windows for recovery verification.
auto_resume_verify_windows: 3
# Healthy duration to reset the consecutive retry budget.
auto_resume_reset_s: 60.0
# Recovery verification deadline.
recovery_verify_timeout: 60.0
# Inter-sample gap for stationary pre-resume capture.
diagnostic_max_sample_gap_s: 0.05
# Permit escalation on limit in stationary pre-resume capture.
diagnostic_shutdown_on_limit: False
```

### Free-air diagnosis

- `extrusion_distance` Required, qualified distance of the single native G1, in mm, greater than 0 and at most 100. At startup and before diagnosis, it must cover at least `detection_length × max(confirm_windows, healthy_windows)`. With defaults, this is 21 mm of effective feed.
- `auto` Start diagnosis after verified clearance. Default `False`. Units and limits: bool.
- `match_speed` Match the fault speed up to the configured speed. Default `False`. Units and limits: bool.
- `speed` E-axis feed rate. Default `3.0`. Units and limits: mm/s; 0.5–6.
- `timeout` Maximum evidence duration in seconds, greater than 0 and at most 180. It must exceed `extrusion_distance / speed + 1` at startup. When `match_speed` picks a lower speed, the same check uses the actual diagnostic speed before the move. Default `60.0`.
- `healthy_windows` Required healthy diagnosis windows. Default `3`. Units and limits: count; ≥1.

### Automatic recovery after diagnosis

Resume is a separate permission. Qualify the pause and recovery macros before enabling it.

- `auto_resume_enabled` Independently opt in to automatic resume after verified diagnosis. Default `False`. Units and limits: bool.
- `manual_recovery_layers` Initial layers that require manual recovery. With both features active, cover at least `z_adjust_first_layers`. Default `1`. Units and limits: layers; ≥1.
- `auto_resume_max_attempts` Consecutive automatic retry budget. Default `2`. Units and limits: count; 1–5.
- `auto_resume_job_max_attempts` Total automatic retries per job. Default `10`. Units and limits: count; 1–100.
- `auto_resume_verify_windows` Healthy windows for recovery verification. Default `3`. Units and limits: count; ≥1.
- `auto_resume_reset_s` Healthy duration to reset the consecutive retry budget. Default `60.0`. Units and limits: s; >0.
- `recovery_verify_timeout` Recovery verification deadline. Default `60.0`. Units and limits: s; >0.
- `diagnostic_max_sample_gap_s` Inter-sample gap for stationary pre-resume capture. Default `0.05`. Units and limits: s; >0.
- `diagnostic_shutdown_on_limit` Permit escalation on limit in stationary pre-resume capture. Default `False`. Units and limits: bool.

## [filament_force_gcode]

Inline actions are optional. The first three receive `TOOL`, `REASON`, `MSG` and `TARGET`. The resume template receives optional `VELOCITY`.

```ini
[filament_force_gcode]
# Runout action.
runout_gcode:
    {action_respond_info("Filament force: runout on T" ~ params.TOOL)}
# First jam action.
jam_gcode:
    {action_respond_info("Filament force: " ~ params.MSG)}
# Preparation before a fault resume.
recover_gcode:
    {action_respond_info("Filament force: checking recovery for T" ~ params.TOOL)}
# Default fault resume action. A custom FILAMENT_FORCE_RESUME_ACTION takes precedence.
resume_gcode:
    {% if params.VELOCITY %}
        RESUME VELOCITY={params.VELOCITY}
    {% else %}
        RESUME
    {% endif %}
```

- `runout_gcode` Runout action. Default: empty.
- `jam_gcode` First jam action. Default: empty.
- `recover_gcode` Preparation before a fault resume. Default: empty.
- `resume_gcode` Default fault resume action. A custom `FILAMENT_FORCE_RESUME_ACTION` takes precedence. Default: empty.

## G-code macros

### Pause and resume actions

Each override has its own native macro section. The plugin supplies defaults when they are omitted.

```ini
# Perform the underlying fault pause.
[gcode_macro FILAMENT_FORCE_PAUSE_ACTION]
gcode:
    PAUSE

# Call the validated resume action.
[gcode_macro FILAMENT_FORCE_RESUME_ACTION]
gcode:
    {% if 'VELOCITY' in params %}
        RESUME VELOCITY={params.VELOCITY}
    {% else %}
        RESUME
    {% endif %}
```

The pause override receives `REASON`. The resume override receives `MODE`, `REASON` and optional `VELOCITY`. Call the underlying pause or resume path. Calling the corresponding `FILAMENT_FORCE_PAUSE` or `FILAMENT_FORCE_RESUME` inside the action would recurse.

### Free-air diagnosis actions

```ini
# Prepare for diagnosis. This example prompts the operator.
[gcode_macro FILAMENT_FORCE_JAM_ACTION]
gcode:
    {action_respond_info("Filament force: confirm nozzle clearance before diagnosis")}

# Report persistent free-air resistance and keep paused.
[gcode_macro FILAMENT_FORCE_CONFIRMED_JAM_ACTION]
gcode:
    {action_respond_info("Filament force: high resistance confirmed in free air")}
```

`FILAMENT_FORCE_JAM_ACTION` runs after a confirmed fault pause. It receives `TOOL`, `FORCE_G`, `TARGET`, `FIRST_LAYER`, `SOURCE` and `E_SPEED`. The example reports a message. After verified parking, motion drain with `M400`, and physical clearance, a qualified preparation macro can call `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`.

`FILAMENT_FORCE_CONFIRMED_JAM_ACTION` receives those fields and `DIAG_MEAN_G`, `DIAG_PEAK_G` and `RESULT`. Keep the print paused for inspection.

### Toolchange helpers

```ini
# Suppress scoring before parking or pickup.
[gcode_macro FILAMENT_FORCE_SUPPRESS_BEGIN]
gcode:
    FILAMENT_FORCE_SUPPRESS ENABLE=1

# Release suppression and handle the former tare.
[gcode_macro FILAMENT_FORCE_SUPPRESS_END]
gcode:
    {% if 'TOOL' in params %}
        FILAMENT_FORCE_SET_TOOL TOOL={params.TOOL|int}
        FILAMENT_FORCE_SUPPRESS ENABLE=0
    {% else %}
        FILAMENT_FORCE_SUPPRESS ENABLE=0 REVALIDATE=1
    {% endif %}
```

Use BEGIN before parking or pickup. After pickup call END with `TOOL=<n>`. After an empty park call END without a tool. Requalify tare for the current tool after changing it or clearing the old reference.

## Command reference

Square brackets indicate optional arguments. Angle brackets mark a value to fill in.

### Inspect, tune and manage history

| Command | Behavior |
|---|---|
| `FILAMENT_FORCE_QUERY [TOOL=<n>]` | Report arming, force bands, model persistence and recovery status. Defaults to the active tool. |
| `FILAMENT_FORCE_SET [OPTION=value ...]` | Change runtime settings until restart. Adjustments are refused while recovery is running. |
| `FILAMENT_FORCE_RESET [TOOL=<n>]` | Clear the selected tool's history and request persistence. Defaults to the active tool. Resolve any pending fault first, then requalify tare for learning. |
| `FILAMENT_FORCE_SET_TOOL TOOL=<n>` | Switch the active history, reset the window and invalidate the previous tare. Call after a real tool change. |

```gcode
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
```

| SET group | Arguments |
|---|---|
| Monitoring and logs | `ENABLE`, `DEBUG_LOG`, `QUIET` |
| Detection and windows | `OH_SHIT_FORCE`, `MODEL_LEARNING`, `SIGMA_JAM`, `RUNOUT_DETECTION`, `HIGH_SIGMA`, `MIN_DELTA_G`, `CONFIRM_WINDOWS`, `RECOVER_WINDOWS`, `DROP_RATIO`, `RUNOUT_MAX_LEVEL_G`, `DETECTION_LENGTH`, `MIN_E_SPEED`, `IDLE_RESET_S`, `MIN_LEARN_S` |
| Model | `SPEED_BINS`, `HISTORY_N`, `MIN_LEARN_WINDOWS` |
| Active presence check | `PROBE_SPIKE_G`, `PROBE_RETRACT_MM`, `PROBE_EXTRA_PRIME_MM`, `PROBE_FEEDRATE` |

`ENABLE` corresponds to the startup setting `continuous_detection`. Use `0` or `1` for boolean arguments. Sampling or history changes can rebuild learned history. Structured logs use `filament_force ev=window`, `skip`, `model_validate` and `trip`.

### Tare and toolchange suppression

| Command | Behavior |
|---|---|
| `FILAMENT_FORCE_TARE CONFIRM=1 [CHECK=<0/1>]` | At stable printing temperature with the unloaded nozzle clear and motion settled, `CHECK=1` reports the signed reference. Default `CHECK=0` locks the job tare when the configured measured reference qualifies. |
| `FILAMENT_FORCE_SUPPRESS ENABLE=<0/1> [REVALIDATE=<0/1>]` | Enable or end temporary suppression. `REVALIDATE=1` clears the former tare when suppression ends. |

### Fault pause, diagnosis and recovery

| Command | Behavior |
|---|---|
| `FILAMENT_FORCE_PAUSE` | Request a plugin-owned pause during an active print, with reason `manual`. |
| `FILAMENT_FORCE_DIAG_READY CLEARANCE=1` | Acknowledge clearance during paused preparation after verified parking and motion drain. |
| `FILAMENT_FORCE_DIAGNOSE CLEARANCE=1 [RECOVER=<0/1>]` | Run one configured free-air extrusion for the paused jam. Default `RECOVER=0` stops at diagnosis. `RECOVER=1` requests resume if enabled and all gates qualify. Internal scheduling uses `GENERATION`. |
| `FILAMENT_FORCE_RESUME [VELOCITY=<mm/s>]` | Resume a plugin-owned pause after resolving the fault. Forwards optional velocity to the action. |
| `FILAMENT_FORCE_Z_ACK CONFIRM=1` | At idle after physically reconciling coordinates, clear the acknowledged ledger state. This action applies no offset. |

### Active checks, tests and calibration

These commands drive the extruder, and the runout test heats it. Use qualified conditions and direct supervision.

| Command | Behavior |
|---|---|
| `FILAMENT_FORCE_CHECK_SPIKE [SPIKE_G=<gf>] [RETRACT=<mm>] [EXTRA_PRIME=<mm>] [FEEDRATE=<mm/s>]` | Retract and prime to check for filament. Omitted values use the base options. Read `last_probe_spike` and `last_probe_delta_g` from a subsequent macro. |
| `FILAMENT_FORCE_TEST_RUNOUT RETRACT=<mm> TEMP=<°C> [SPEED=4.0] [RETRACT_SPEED=30.0]` | Supervised heated runout test with a valid hot tare and active monitoring. Speeds are in mm/s. At idle the result is reported to the console. |
| `FILAMENT_FORCE_CAL_OH_SHIT [MAX_TEMP=50] [EXTRUDE=8] [SPEED=2] [MARGIN=0.5] [APPLY=1]` | Cold-extrusion force calibration. Temperature is °C, distance mm and speed mm/s. `0 < MARGIN ≤ 1`. `APPLY=0` still moves the extruder and only reports the proposal. |

For cold calibration, the proposal is peak force times `MARGIN`. Both values must exceed the existing threshold to be accepted. Use `SAVE_CONFIG` to persist an applied threshold. See the [user guide](USER_GUIDE.md#advanced-calibration-and-false-alarms) for when this optional operation is appropriate.

### Related Klipper commands

| Command | Role |
|---|---|
| `FILAMENT_FORCE_PREFLIGHT` | Check for new samples before warm-up and read missing layer totals from an OrcaSlicer header. |
| `SET_PRINT_STATS_INFO CURRENT_LAYER=<n>` | Supplies one-based slicer layers for online correction, learning and recovery. |
| `M400` | Waits for queued motion, including parking before clearance acknowledgement. |
| `PAUSE` / `RESUME [VELOCITY=<mm/s>]` | Ordinary pauses keep the existing macros. With a pending fault, `RESUME` runs the plugin checks first and forwards optional `VELOCITY` to the recovery action. That action can call `RESUME` to invoke the existing macro. Do not bind the UI to a renamed base command, which skips these checks. |
| `SAVE_CONFIG` | Saves accepted configuration changes, including the calibrated force threshold. |

See [Klipper G-code reference](https://www.klipper3d.org/G-Codes.html).

## Migrating older CFGs

See the [legacy configuration map in the version archive](../CHANGELOG.md#migrating-older-cfgs).
