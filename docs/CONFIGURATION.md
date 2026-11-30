# Configuration reference

[简体中文](CONFIGURATION.zh-CN.md) | English

The two primary jam algorithms and distinct time-filter, E-window, model-history and confirmation structures are detailed in [First-stage jam detection algorithms and configuration](JAM_DETECTION.md).

For the v0.2 framework integrated via PR #6/#7. Values below are source defaults, not universal safe settings. Options belong to `[filament_force]`; merge only needed settings into the existing machine CFG. `g` denotes calibrated gram-force equivalent readings, not newtons. E speed is filament feed speed. Do not overwrite the machine CFG or duplicate SAVE_CONFIG keys.

## Connection and signal

| Option | Default | Units / constraint | Meaning | Runtime SET |
|---|---|---|---|---|
| `sensor` | `load_cell_probe` | object | Calibrated load-cell object; verify firmware streaming interface. | — |
| `extruder` | `extruder` | object | Extruder object used for commanded E position and heater. | — |
| `continuous_detection` | `True` | bool | Initial enable state; idle is not armed. | ENABLE |
| `detection_length` | `7.0` | mm; >0 | Forward filament travel per evaluation window, not XY distance. | ✓ |
| `min_e_speed` | `0.5` | mm/s; >0 | Minimum forward E speed to score. | ✓ |
| `rolling_window` | `0.05` | s; >0 | Moving mean force interval. | — |
| `poll_interval_ms` | `250` | ms; 50–2000 | Host polling of E position. | — |
| `idle_reset_s` | `0.3` | s; >0 | Idle gap clearing partial window. | ✓ |
| `min_learn_s` | `1.5` | s; ≥0 | Minimum duration for first window after idle; short beads skip both scoring and learning. | ✓ |
| `baseline_time` | `0.15` | s; >0 | Legacy option retained for config and model migration. Hot tare uses tare_duration. | — |
| `baseline_max_span_g` | `100.0` | g; >0 | Maximum baseline sample range. | — |
| `tare_duration` | `1.0` | s; >0, ≤5 | Hot tare capture duration. | — |
| `tare_reference_g` | unset | gf; signed | Measured hot unloaded reference, required to lock tare. | — |
| `tare_reference_tolerance_g` | `100.0` | gf; >0 | Maximum offset from the unloaded reference. | — |
| `baseline_timeout_s` | `3.0` | s; >0 | Legacy option. Positive print G-code is rejected before queuing if tare is missing. | — |
| `sensor_timeout_s` | `2.0` | s; >0 | Stale stream watchdog; protection pause/escalation. | — |
| `sample_max_age_s` | `1.0` | s; >0 | Maximum accepted sample age relative to estimated MCU print time. | — |
| `window_max_sample_gap_s` | `0.05` | s; >0 | Max intersample gap; also breaks hard-force dwell evidence. | — |
| `window_min_samples` | `5` | count; ≥2 | Minimum samples in a qualified window. | — |

## Statistics and interlock

| Option | Default | Units / constraint | Meaning | Runtime SET |
|---|---|---|---|---|
| `speed_bins` | `1.0, 2.0, 4.0, 7.0` | mm/s; strictly increasing >0 | Interior E-speed boundaries; five bins by default. | ✓ |
| `history_n` | `16` | count; ≥5 | Rolling sample capacity per bin/global reference; must be at least min_learn_windows for maturity. | ✓ |
| `min_learn_windows` | `5` | count; ≥2 | Samples needed for reference maturity; not layer count. | ✓ |
| `min_delta_g` | `15.0` | g; >0 | Absolute standard-deviation floor and minimum mean for LOW. | ✓ |
| `high_sigma` | `4.0` | ratio; >0 | Multiplier for upper statistical band. | ✓ |
| `sigma_jam` | `True` | bool | Enable statistical HIGH trip; hard threshold remains independent. | ✓ |
| `drop_ratio` | `0.35` | ratio; 0–1 | Relative LOW threshold cap. | ✓ |
| `runout_max_level_g` | `80.0` | g; ≥0 | Absolute LOW threshold cap. | ✓ |
| `confirm_windows` | `3` | count; ≥1 | Consecutive eligible abnormal windows before trip. | ✓ |
| `recover_windows` | `2` | count; ≥1 | Consecutive healthy windows clearing suspect flag. | ✓ |
| `confirm_max_gap_s` | `30.0` | s; >0 | Expire confirmation evidence across long gaps or reversed time. | — |
| `oh_shit_force` | `4000.0` | g; >0 | Absolute force limit; validate safe value on hardware; avoid duplicate SAVE_CONFIG key. | ✓ |
| `jam_dwell_s` | `0.15` | s; >0 | Continuous qualified hard-force exceedance duration. | — |

## Model storage and logs

| Option | Default | Units / constraint | Meaning | Runtime SET |
|---|---|---|---|---|
| `model_persistence` | `True` | bool | Persist healthy statistical windows. | — |
| `model_file` | `~/printer_data/config/filament_force_model.json` | path | Base filename; non-default profile adds hash. | — |
| `model_profile` | `default` | string | Change on sensor mount, calibration, material or process changes; separate file. | — |
| `model_save_interval` | `60.0` | s; >0 | Periodic checkpoint; learning maturity and job-end also save. | — |
| `debug_log` | `False` | bool | Detailed structured window/skip/validation logs to klippy.log only. | ✓ |
| `quiet` | `False` | bool | Suppress routine console notices, not safety trips/save failures. | ✓ |

## Free-air diagnosis

| Legacy flat option | Default | Meaning |
|---|---|---|
| diagnostic_enabled | False | Allow supervised diagnosis |
| diagnostic_auto | False | Automatic diagnosis after explicit safe clearance |
| diagnostic_match_speed | False | Match incident speed up to configured speed |
| diagnostic_speed | 3.0 | E-axis filament mm/s, 0.5–6 |
| diagnostic_max_extrusion | 0 | Single native G1 distance, mm, 0–100; zero refuses motion |
| diagnostic_timeout | 60 | Evidence deadline, s; not a motion cancellation timer |
| diagnostic_healthy_windows | 3 | Consecutive trusted healthy windows |

Old pulse/min/max/baseline-span and max-pending options are accepted for migration
but do not select continuous diagnostic scoring. diagnostic_max_sample_gap_s
and diagnostic_shutdown_on_limit (default False) apply to legacy stationary
pre-resume capture. A single native G1 is not cancellable by ordinary PAUSE.
Only configure a hardware-qualified distance, sufficient for the selected
confirmation windows; do not enable unattended diagnosis before validation.

## Optional modular CFG

```ini
[filament_force]
sensor: load_cell_probe

[filament_force_signal]
# tare_reference_g: <measured signed grams-force>
tare_duration: 1.0
rolling_window: 0.05
detection_length: 7.0

[filament_force_strategy absolute_force]
force_limit: 4000.0
dwell_s: 0.15

[filament_force_strategy statistical_force]
statistical_strategy: statistical_force
high_sigma: 4.0
confirm_windows: 3

[filament_force_model speed_bin]
history_n: 16
min_learn_windows: 5
learn_from_layer: 2
persistence: True

[filament_force_diagnostic]
enabled: False
auto: False
match_speed: True
speed: 3.0
extrusion_distance: 0
timeout: 60.0
healthy_windows: 3

[filament_force_recovery]
auto_resume_enabled: False
first_layer_z_enabled: False
z_adjust_first_layers: 1
first_layer_z_step: 0.05
first_layer_z_max_total: 0.15
z_adjust_statistical_strategy: force_error
```

Move options out of the flat section when using a scoped section. Free-air diagnosis shares the printing detector's force limit, dwell, statistical strategy and confirmation settings. The defaults need three valid 7 mm windows, or at least 21 mm of usable filament travel. An old diagnostic strategy setting is accepted when it matches the primary detector. A legacy zero force limit inherits the primary limit.

`learn_from_layer` defaults to 2 and includes layer 2. Unknown-layer or mixed-layer windows can still score against the existing model. Those windows cannot train it.

### Hot tare

1. At printing temperature, with the stationary nozzle clear and the extruder confirmed unloaded,
   run `FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1`. Record the signed force it reports.
2. Set `tare_reference_g` to that measurement. In `PRINT_START`, call
   `FILAMENT_FORCE_TARE CONFIRM=1` after the final contact probe and a move to
   verified clearance, before the first positive print extrusion.
3. Pause, diagnosis and recovery preserve the valid job tare. Tool changes or
   empty parks require a new qualification. Legacy `tare_mode: auto` and `manual`
   both use the same command and checks. Models with a matching legacy fingerprint
   remain pending until live print windows validate their references.

## Recovery and first layer

| Option | Default | Units / constraint | Meaning | Runtime SET |
|---|---|---|---|---|
| `auto_resume_enabled` | `False` | bool | Opt-in automatic resume; require validated hardware and hooks. | — |
| `auto_resume_max_attempts` | `2` | count; 1–5 | Consecutive ordinary automatic retry budget. | — |
| `auto_resume_job_max_attempts` | `10` | count; 1–100 | Total automatic attempts per job. | — |
| `auto_resume_reset_s` | `60.0` | s; >0 | Sustained healthy observed printing to reset consecutive budget. | — |
| `auto_resume_verify_windows` | `3` | count; ≥1 | Healthy windows required for ordinary recovery. | — |
| `recovery_verify_timeout` | `60.0` | s; >0 | Verification deadline. | — |
| `first_layer_z_enabled` | `False` | bool | Enable online Z correction in the first N layers. | — |
| `first_layer_z_step` | `0.05` | mm; >0 and ≤0.05 | Positive fixed correction step. | — |
| `first_layer_z_max_adjustments` | `3` | count; 1–10 | Maximum adjustment count. | — |
| `first_layer_z_max_total` | `0.15` | mm; >0 and ≤0.2 | Cumulative compensation budget. | — |
| `first_layer_z_cooldown_s` | `10.0` | s; ≥0 | Minimum time between corrections. | — |
| `first_layer_z_max_height` | unset | mm; >0 | Optional additional G-code Z ceiling. | — |
| `z_adjust_first_layers` | `1` | layers; ≥1 | Number of eligible layers starting at layer 1. | — |
| `z_adjust_statistical_strategy` | `force_error` | `force_error` / `fixed` | Selects statistical-HIGH response. Absolute force always uses the fixed step. | — |
| `z_adjust_force_slope_g_per_mm` | unset | g/mm; >0 | Measured force-to-gap slope for force-error correction. | — |
| `z_ownership_file` | `~/printer_data/config/filament_force_z_ownership.json` | path | Separate coordinate ledger; never discard unresolved ownership. | — |

## Active spike test and event API

| Option | Default | Units / constraint | Meaning | Runtime SET |
|---|---|---|---|---|
| `probe_retract_mm` | `3.0` | mm; >0 | Active presence-test retract distance. | ✓ |
| `probe_extra_prime_mm` | `0.2` | mm; ≥0 | Extra prime distance after retract. | ✓ |
| `probe_spike_g` | `50.0` | g; >0 | Minimum force excursion for presence test. | ✓ |
| `probe_feedrate` | `30.0` | mm/s; >0 | E speed for presence test; converted to G-code F in mm/min. | ✓ |
| `event_enabled` | `True` | bool | Enable native Klippy events and status journal. | — |
| `event_window_s` | `30.0` | s; 1–60 | Pre-event force trace retention duration. | — |
| `event_max_points` | `512` | count; 16–2048 | Maximum returned force envelope points. | — |
| `runout_gcode` | `(empty)` | G-code | Optional runout template. | — |
| `jam_gcode` | `(empty)` | G-code | Optional legacy jam template. | — |
| `recover_gcode` | `(empty)` | G-code | Optional recovery template; validate motion. | — |
| `resume_gcode` | `(empty)` | G-code | Optional native resume fallback; validate PAUSE_STATE restore. | — |

## Commissioning and hardware changes

```ini
# Merge into the existing [filament_force] section
model_persistence: True
model_profile: PEEK_probe_v2
debug_log: True
quiet: False
diagnostic_enabled: False
diagnostic_auto: False
auto_resume_enabled: False
first_layer_z_enabled: False
```

The profile name is illustrative; non-default profiles use separate hashed files. Query the actual filename with `FILAMENT_FORCE_QUERY`. Revalidate calibration, warm baseline, stream gaps and safe load after hardware changes, then learn fresh. Older fingerprints can be rejected as incompatible. Do not relax protection to hide noise or missing data. Cold-extrusion calibration is an optional high-load experiment, not a first-use requirement.

```gcode
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
FILAMENT_FORCE_QUERY
```

SET changes runtime settings; restart reloads CFG. Structured `filament_force ev=window` logs include raw_g, mean_g, stdev_g, z, kind, learned, streak and skip; skip, model_validate and trip records are also available. Maturity triggers a console notice and checkpoint. Quiet suppresses routine notices, not fault logging. Inspect model_state, pending_validation, model_save, model_save_error, window_quality, invalid_windows and Z ownership. Do not reset an unresolved fault or delete/acknowledge a ledger to bypass coordinate reconciliation.

See [fault pause/resume](RECOVERY.md), [events](EVENTS.md) and [principles](JAM_DETECTION.md). Automatic recovery requires a validated resume_gcode or custom RESUME_ACTION and all other gates. Lifecycle commands must not recursively invoke their own action hooks.


Runtime SET column: ✓ means configurable through FILAMENT_FORCE_SET; — requires CFG/restart. Runtime edits of fingerprinted values can make saved models incompatible with unchanged CFG. Sampling/history changes may rebuild histories; do not reset an unresolved fault.
