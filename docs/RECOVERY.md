# Diagnosis & recovery

English | [简体中文](RECOVERY.zh-CN.md) · [Home](../README.md)

> Reference: integrated v0.2 (#6/#7); diagrams are schematic. Automatic diagnosis, resume and Z compensation are opt-in and have not been qualified on hardware.

![Fig. 5. Both jam sources share one diagnosis path.](media/en/05-strategies.svg)

*Fig. 5. Both jam sources share one diagnosis path.*
Core pauses before the weak preparation hook `FILAMENT_FORCE_JAM_ACTION`. Custom hook receives TOOL, SOURCE, FORCE_G, E_SPEED, TARGET, FIRST_LAYER. Only after a safe machine-specific park and M400 may it issue `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`. Default grants no clearance. `FILAMENT_FORCE_CONFIRMED_JAM_ACTION` handles repeated high free-air resistance and defaults to a paused message; adds DIAG_MEAN_G, DIAG_PEAK_G, RESULT. Runout remains separate.

![Fig. 6. Physical interpretation; not proof of flow.](media/en/06-free-air.svg)

*Fig. 6. Physical interpretation; not proof of flow.*

One finite native G1 E uses the inherited tare and frozen printing model with independent distance windows and shared strategies. No learning. Distance defaults to zero (refuse motion), speed to 3 mm/s. Hard-force dwell is shared, publishes a force-limit event immediately and retains pause after drain; PAUSE cannot revoke queued G1. Healthy force does not prove flow.

![Fig. 8. Bounded feedback, not a fitted force–gap curve.](media/en/08-z-feedback.svg)

*Fig. 8. Bounded feedback, not a fitted force–gap curve.*
Recovery requires opt-in, same tool/temperature, known layer, validated model and explicit tested resume_gcode or custom RESUME_ACTION. Non-first layer never adjusts Z. Layer 1 also requires first_layer_z_enabled and original homed/height gate. Shift compatible PAUSE_STATE base_position, homing_position and last_position together; verify restored origin. Default +0.02 mm, maximum 3 and 0.06 mm per job, cooldown 10 s. Compare normalized deviations: improvement = 1 − z_after/z_before when z_before > 0 and based on comparable window data. Hard peaks are not comparable. Two healthy first-layer windows or three ordinary windows complete verification; 60 s timeout, low/no improvement/budget exhaustion pause. Healthy observed printing for 60 s resets consecutive attempts, not total or Z budget. On job end attempt to undo only owned offsets when origin is unchanged; manual check after crash.

![Fig. 9. Principal state transitions; all motion remains conditional.](media/en/09-fsm.svg)

*Fig. 9. Principal state transitions; all motion remains conditional.*


## Exact diagnostic and recovery gates

Distance windows reuse the same rolling mean and relative force statistic. Only trusted reference windows can count as healthy; later anomalies revoke provisional health. Recovery requires enough consecutive healthy windows, matching speed references, same tool/temperature and drained motion. First-layer recovery stays paused if Z compensation is disabled.

Recovery additionally requires a band/hard incident (not model_validation), known layer, both trusted bins/global reference, the same active extruder, actual and target temperatures each within 10 °C of the original positive target, heater.can_extrude, and a tested resume template or custom action. A hard trip during VERIFYING is diagnosed but cannot automatically recover. First-layer adjustment also requires every diagnostic window mean ≤ first_layer_z_max_force. Non-first-layer attempts use the ordinary budget; first-layer steps use the separate per-job Z budget.

VERIFYING counts healthy windows and consecutive bad windows. NONE resets bad; a bad window resets healthy. A missing/unvalidated reference resets healthy; short windows are skipped. At confirm_windows bad (default 3), HIGH may retry if budget remains and first-layer normalized improvement is sufficient; LOW or insufficient improvement stops verification. Independent 60 s watchdog can pause even without usable windows. Failure is not always a recovery_failed event; inspect recovery_state and recovery_failure as well. A pause request is not an emergency hardware stop.


The total automatic attempt cap defaults to 10 per job, independent of consecutive and Z budgets. Current coordinate ledger, transactions and generation guards: [diagnostic recovery](diagnostic-recovery.md).
