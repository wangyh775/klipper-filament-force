# Configuration reference

[简体中文](CONFIGURATION.zh-CN.md) | English

The two primary jam algorithms and distinct time-filter, E-window, model-history and confirmation structures are detailed in [First-stage jam detection algorithms and configuration](JAM_DETECTION.md).

Use the base `[filament_force]` section, optional online Z and free-air diagnosis sections, and separate G-code actions. Values below are code defaults. The [full-feature example](../filament_force.cfg) explicitly enables online correction, automatic diagnosis and automatic resume. Qualify its settings on the actual machine before including it. Force uses calibrated gram-force equivalents (gf).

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
| `baseline_time` | `0.15` | s; >0 | Force-calibration dwell input and model fingerprint. | — |
| `baseline_max_span_g` | `100.0` | g; >0 | Maximum baseline sample range. | — |
| `tare_duration` | `1.0` | s; >0, ≤5 | Hot tare capture duration. | — |
| `tare_reference_g` | unset | gf; signed | Measured hot unloaded reference, required to lock tare. | — |
| `tare_reference_tolerance_g` | `100.0` | gf; >0 | Maximum offset from the unloaded reference. | — |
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
| `learn_from_layer` | `2` | layer; ≥1 | First layer accepted for model learning. | — |
| `min_delta_g` | `15.0` | g; >0 | Absolute standard-deviation floor and minimum mean for LOW. | ✓ |
| `high_sigma` | `4.0` | ratio; >0 | Multiplier for upper statistical band. | ✓ |
| `sigma_jam` | `True` | bool | Enable statistical HIGH trip; hard threshold remains independent. | ✓ |
| `statistical_strategy` | `statistical_force` | detector name | Statistical scoring strategy. | — |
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

### Hot tare

1. At printing temperature, with the stationary nozzle clear and the extruder unloaded, run `FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1` and record the signed reading.
2. Set `tare_reference_g` to that measurement. In `PRINT_START`, call `FILAMENT_FORCE_TARE CONFIRM=1` after the final contact probe and a move to verified clearance, before the first positive print extrusion.
3. Pausing and recovery preserve a valid job tare. Requalify after changing tools or parking empty. Restored models remain pending until live windows validate them.

## Online Z correction

Adding `[filament_force_z_adjust]` enables this stage. Omit the section to use basic monitoring without online correction. Verify that a positive Z correction increases the nozzle gap, and provide trustworthy layer reporting. The base section's detection windows and `recover_windows` also govern verification after online correction.

| Option | Default | Units / constraint | Meaning |
|---|---|---|---|
| `z_adjust_first_layers` | `1` | layers; ≥1 | Eligible layers starting at layer 1. |
| `first_layer_z_max_height` | unset | mm; finite, >0 | Optional extra G-code Z ceiling. |
| `first_layer_z_step` | `0.05` | mm; >0 and ≤0.05 | Positive fixed step. |
| `first_layer_z_max_total` | `0.15` | mm; >0 and ≤0.2 | Total compensation budget. |
| `first_layer_z_max_adjustments` | `3` | count; 1–10 | Maximum corrections per job. |
| `first_layer_z_cooldown_s` | `10.0` | s; ≥0 | Minimum interval between corrections. |
| `z_adjust_statistical_strategy` | `force_error` | `force_error` or `fixed` | Statistical HIGH step selection. Absolute force uses the fixed step. |
| `z_adjust_force_slope_g_per_mm` | unset | gf/mm; finite, >0 | Measured force-to-gap slope, required for `force_error`. |

## Paused free-air diagnosis and automatic recovery

Adding `[filament_force_diagnostic]` enables diagnosis after an owned pause. The entire queued extrusion, nozzle clearance, temperature and ejecta path require hardware qualification. With the default detector, three valid 7 mm confirmation windows require at least 21 mm of usable filament travel. The diagnosis uses the base force limits, dwell and statistical confirmation. The example's 24 mm is illustrative. Ordinary PAUSE cannot reliably cancel a queued native G1. [Diagnosis procedure](DIAGNOSTIC.md)

| Option | Default | Units / constraint | Meaning |
|---|---|---|---|
| `auto` | `False` | bool | Start diagnosis after verified clearance. |
| `match_speed` | `False` | bool | Match the fault speed up to the configured speed. |
| `speed` | `3.0` | mm/s; 0.5–6 | E-axis feed rate. |
| `extrusion_distance` | required | mm; >0 and ≤100 | Qualified distance of the single native G1. |
| `timeout` | `60.0` | s; >0 and ≤180 | Maximum evidence duration. |
| `healthy_windows` | `3` | count; ≥1 | Required healthy diagnosis windows. |
| `diagnostic_max_sample_gap_s` | `0.05` | s; >0 | Inter-sample gap for stationary pre-resume capture. |
| `diagnostic_shutdown_on_limit` | `False` | bool | Permit escalation on limit in stationary pre-resume capture. |
| `auto_resume_enabled` | `False` | bool | Independently opt in to automatic resume after verified diagnosis. |
| `manual_recovery_layers` | `1` | layers; ≥1 | Initial layers that require manual recovery. With both features active, cover at least `z_adjust_first_layers`. |
| `auto_resume_max_attempts` | `2` | count; 1–5 | Consecutive automatic retry budget. |
| `auto_resume_job_max_attempts` | `10` | count; 1–100 | Total automatic retries per job. |
| `auto_resume_verify_windows` | `3` | count; ≥1 | Healthy windows for recovery verification. |
| `auto_resume_reset_s` | `60.0` | s; >0 | Healthy duration to reset the consecutive retry budget. |
| `recovery_verify_timeout` | `60.0` | s; >0 | Recovery verification deadline. |

## G-code actions

Specify optional inline templates in `[filament_force_gcode]`. Each option is empty by default. Native `[gcode_macro ...]` overrides stay in their own sections. Leave the full-feature example's recovery action enabled only after verifying your printer's underlying PAUSE/RESUME path.

| Option | Meaning |
|---|---|
| `runout_gcode` | Runout action. |
| `jam_gcode` | First jam action. |
| `recover_gcode` | Preparation before a fault resume. |
| `resume_gcode` | Default fault resume action. A custom `FILAMENT_FORCE_RESUME_ACTION` takes precedence. |

## Migrating older CFGs

Back up the active CFG, force model and Z ledger before upgrading. Keep each option in its new section. Previous section aliases and the flat forms of moved options produce a migration error at startup.

- Move old signal, absolute/statistical strategy and speed-bin model values to `[filament_force]`. Rename `force_limit` to `oh_shit_force`, `dwell_s` to `jam_dwell_s`, and `persistence`, `file`, `profile`, `save_interval` to their `model_` names. Keep a `SAVE_CONFIG` force limit in `printer.cfg` without duplicating it in the include.
- If `first_layer_z_enabled` was true, move the Z settings to `[filament_force_z_adjust]` and remove the old switch. If it was false or absent, omit that section. Keep the existing `z_ownership_file` path in the base section even when Z correction is disabled.
- If old `diagnostic_enabled` or `enabled` was true, retain `[filament_force_diagnostic]` and remove the switch. Map flat `diagnostic_auto`, `diagnostic_match_speed`, `diagnostic_speed`, `diagnostic_max_extrusion`, `diagnostic_timeout` and `diagnostic_healthy_windows` to `auto`, `match_speed`, `speed`, `extrusion_distance`, `timeout` and `healthy_windows`. If diagnosis was disabled, omit the section. Move `auto_resume_*` and `recovery_verify_timeout` from the old recovery section into this section. Set `manual_recovery_layers` to the former `z_adjust_first_layers` used for early-layer recovery.
- Move the four `*_gcode` action templates to `[filament_force_gcode]`. Keep independently defined action macros.
- Drop `tare_mode`, `baseline_timeout_s`, `first_layer_z_max_force`, `first_layer_verify_windows`, `first_layer_min_improvement`, `diagnostic_force_limit`, `diagnostic_force_min`, `diagnostic_force_max`, `diagnostic_pulse_mm`, `diagnostic_pulses`, `diagnostic_baseline_span` and `diagnostic_max_pending_mm`. The online Z path verifies with the base detector. Second diagnosis uses the shared detector in place of the retired `filament_force_diagnostic_strategy` sections.

## Commissioning and hardware changes

```ini
# Merge into the existing [filament_force] section
model_persistence: True
model_profile: PEEK_probe_v2
debug_log: True
quiet: False
```

The profile name is illustrative; non-default profiles use separate hashed files. Query the actual filename with `FILAMENT_FORCE_QUERY`. Revalidate calibration, warm baseline, stream gaps and safe load after hardware changes, then learn fresh. Older fingerprints can be rejected as incompatible. Do not relax protection to hide noise or missing data. Cold-extrusion calibration is an optional high-load experiment, not a first-use requirement.

```gcode
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
FILAMENT_FORCE_QUERY
```

SET changes runtime settings; restart reloads CFG. Structured `filament_force ev=window` logs include raw_g, mean_g, stdev_g, z, kind, learned, streak and skip; skip, model_validate and trip records are also available. Maturity triggers a console notice and checkpoint. Quiet suppresses routine notices, not fault logging. Inspect model_state, pending_validation, model_save, model_save_error, window_quality, invalid_windows and Z ownership. Do not reset an unresolved fault or delete/acknowledge a ledger to bypass coordinate reconciliation.

See [fault pause/resume](RECOVERY.md), [events](EVENTS.md) and [principles](JAM_DETECTION.md). Automatic recovery requires a validated resume_gcode or custom RESUME_ACTION and all other gates. Lifecycle commands must not recursively invoke their own action hooks.


Runtime SET column: ✓ means configurable through FILAMENT_FORCE_SET; — requires CFG/restart. Runtime edits of fingerprinted values can make saved models incompatible with unchanged CFG. Sampling/history changes may rebuild histories; do not reset an unresolved fault.
