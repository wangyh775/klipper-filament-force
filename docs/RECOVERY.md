# Fault pause, recovery and first-layer Z

English | [简体中文](RECOVERY.zh-CN.md) · [Home](../README.md) · [System architecture](ARCHITECTURE.md)

> Current v0.2 implementation. Diagrams are schematic; hardware qualification is outstanding.

## Independent fault lifecycle and execution hooks

Native PAUSE/RESUME are unchanged. FILAMENT_FORCE_PAUSE requests a module-owned pause (manual reason, no fabricated jam); automatic detections use the same internal path. FILAMENT_FORCE_RESUME authorizes manual recovery only of an acknowledged module-owned pause, not a normal pause. Automatic recovery shares the execution hook. Already-paused external jobs are not claimed.

```ini
[gcode_macro FILAMENT_FORCE_PAUSE_ACTION]
gcode:
    PAUSE

[gcode_macro FILAMENT_FORCE_RESUME_ACTION]
gcode:
    RESUME {("VELOCITY=" ~ params.VELOCITY) if "VELOCITY" in params else ""}
```

Both are optional weak overrides; omit to use defaults. Default resume prefers an existing resume_gcode, otherwise native RESUME. Both receive REASON; resume receives MODE and optional VELOCITY. Never call a lifecycle command from its own hook. Acknowledge actual pause/resume; resume waits up to 2 s for print_stats after clearing native pause. Error/timeout retains the fault latch and safety escalation. The native RESUME command is not intercepted; watchdog detects bypass, not instantaneously. Ordinary PAUSE during an existing fault pause is not distinguishable from a duplicate without macro cooperation. Never reset a pending fault. pause_context retains pause_id, owner, reason, incident, phase and acknowledgements; resumed is historical, job reset clears it. Only acknowledged transitions publish module pause/resume events.

## Recovery gates and bounded Z strategy

![Fig. 8. Bounded feedback, not a fitted force–gap curve.](media/en/08-z-feedback.svg)

*Fig. 8. Bounded feedback, not a fitted force–gap curve.*
Recovery requires opt-in, same tool/temperature, known layer, validated model and explicit tested resume_gcode or custom RESUME_ACTION. Non-first layer never adjusts Z. Layer 1 also requires first_layer_z_enabled and original homed/height gate. Shift compatible PAUSE_STATE base_position, homing_position and last_position together; verify restored origin. Default +0.02 mm, maximum 3 and 0.06 mm per job, cooldown 10 s. Compare normalized deviations: improvement = 1 − z_after/z_before when z_before > 0 and based on comparable window data. Hard peaks are not comparable. Two healthy first-layer windows or three ordinary windows complete verification; 60 s timeout, low/no improvement/budget exhaustion pause. Healthy observed printing for 60 s and at least 3 eligible healthy windows resets consecutive attempts, not total or Z budget. On job end attempt to undo only owned offsets when origin is unchanged; manual check after crash.

![Fig. 9. Principal state transitions; all motion remains conditional.](media/en/09-fsm.svg)

*Fig. 9. Principal state transitions; all motion remains conditional.*


Recovery additionally requires a band/hard incident (not model_validation), known layer, both trusted bins/global reference, the same active extruder, actual and target temperatures each within 10 °C of the original positive target, heater.can_extrude, and a tested resume template or custom action. A hard trip during VERIFYING is diagnosed but cannot automatically recover. First-layer adjustment also requires every diagnostic pulse mean ≤ first_layer_z_max_force. Non-first-layer attempts use the ordinary budget; first-layer steps use the separate per-job Z budget.

VERIFYING counts healthy windows and consecutive bad windows. NONE resets bad; a bad window resets healthy. A missing/unvalidated reference resets healthy; short windows are skipped. At confirm_windows bad (default 3), HIGH may retry if budget remains and first-layer normalized improvement is sufficient; LOW or insufficient improvement stops verification. Independent 60 s watchdog can pause even without usable windows. Inspect recovery_state and recovery_failure as well; delivery of recovery_failed is best effort. A pause request is not an emergency hardware stop.



Automatic recovery also requires explicit clearance, compatible diagnosis and trusted references; see [Diagnosis](DIAGNOSTIC.md).

Quantitative first-layer fixed-step and repeat-correction conditions (defaults):

$\Delta Z=0.02\ \mathrm{mm},\qquad Z_{\mathrm{sum}}+\Delta Z\le0.06\ \mathrm{mm}$

$z_{\mathrm{after}}\le(1-\eta)z_{\mathrm{before}},\qquad \eta=0.15,\quad z_{\mathrm{before}}>0$

An initial hard-force incident has no comparable before_z and cannot use this rule for automatic repeat correction. Automatic verification freezes learning; missing/pending references or invalid windows clear evidence, as does a nonpositive gap or a gap beyond confirm_max_gap_s. Supervised manual recovery returns directly to monitoring after acknowledgement, not dedicated automatic verification. Shutdown, cancel or job completion ends the job; no cross-restart resume.

## Pre-resume baseline and budgets

After recover_gcode and M400, acquire a fresh stationary 0.8 s baseline with 0.25 s delivery allowance. Missing/gapped samples, movement/context changes, force cap or drift exceeding baseline_max_span_g refuse automatic resume. Retain the qualified reference across re-arming; resume macro motion is not training data. Manual recovery is supervised; baseline watchdog bounds, not eliminates, the blind interval. Automatic attempts count before preparation (even if baseline/resume fails). Consecutive automatic, ordinary consecutive, incident-chain, per-job automatic total and manual counters are distinct. The default job cap is 10 including first-layer attempts. Healthy printing resets consecutive counters only; a new fault outside verification resets incident count; job reset clears all. Manual resume does not reset automatic budgets. Retry requires same generation and VERIFYING; first-layer repeated correction additionally requires same speed bin, incident speed within ±20% and sufficient improvement.

## Z transaction

![Persistent Z transaction](media/en/recovery-flow.svg)

The Z ledger is crash-persistent JSON, independent of model profile. Stage and fsync before changing PAUSE_STATE; commit only on observed expected origin. Rollback requires old origin and unchanged saved-state identity. Idle cleanup uses MOVE=0 only if current origin matches; verify before clearing. Unfinished, malformed or ambiguous previous-process records set cleanup_pending/uncertain and block auto recovery; watchdog protects a new job. Never undo across restarts. Cancel affected job, reconcile physical coordinates at idle, then FILAMENT_FORCE_Z_ACK CONFIRM=1; ACK never moves or changes coordinates. Disk failure locks out recovery. Inspect applied_mm, staged_step_mm, origin_mm, before_mm, expected_mm, cleanup_pending and uncertain. Filesystem latency and positive gap direction require hardware validation.

## Configuration

```ini
auto_resume_enabled: False
auto_resume_max_attempts: 2
auto_resume_job_max_attempts: 10
auto_resume_reset_s: 60.0
auto_resume_verify_windows: 3
recovery_verify_timeout: 60.0
first_layer_z_enabled: False
first_layer_z_step: 0.02
first_layer_z_max_adjustments: 3
first_layer_z_max_total: 0.06
first_layer_z_cooldown_s: 10.0
first_layer_z_max_height: 0.60
first_layer_z_max_force: 2000.0
first_layer_verify_windows: 2
first_layer_min_improvement: 0.15
z_ownership_file: ~/printer_data/config/filament_force_z_ownership.json
```

[Full configuration](CONFIGURATION.md) · [Protection](PROTECTION.md) · [Events](EVENTS.md) · [Testing](TESTING.md)
