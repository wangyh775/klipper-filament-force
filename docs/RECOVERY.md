# Fault pause, recovery and online Z correction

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

## Online correction

Adding `[filament_force_z_adjust]` enables online correction. `z_adjust_first_layers` counts eligible layers starting at layer 1. Absolute force
uses the fixed step, default +0.05 mm. Statistical HIGH can use a measured
force-to-gap slope or the fixed step. Both share three adjustments and +0.15 mm
per job. Once the scheduled offset takes effect, the original printing detector
collects fresh evidence. A repeated jam with no available correction goes to
fault pause. Job cleanup removes the plugin's offset when the origin matches.

## Diagnosis and recovery conditions

Free-air diagnosis uses the printing detector's force threshold, dwell and
statistical rules. Its independent default confirmation needs three valid 7 mm
windows. A compatible result requires enough healthy trusted windows, the same
active tool, matching speed and temperature, and a drained move. Early-layer
faults wait for manual recovery. A later-layer incident can resume with tested
macros and explicit auto-resume enabled. The ordinary automatic resume budget
defaults to 10 attempts per job.

## Pre-resume baseline and budgets

The recovery preparation macro runs before a stationary force check (0.8 s plus delivery allowance). Missing samples, motion, a context change, a force trip or drift from the job tare refuses automatic resume. Keep the original qualified tare. The automatic attempt is counted before preparation, including failed attempts. The defaults allow two consecutive automatic attempts and ten per job. Sustained healthy printing resets the consecutive budget while the job total persists. Verification uses the frozen reference and defaults to three healthy windows within 60 s.

## Z transaction

Online correction stages its intent in the persistent Z ledger, queues a native `SET_GCODE_OFFSET` move, verifies the observed origin and commits after the move's planned execution time. Ambiguous or incomplete records block automatic recovery. After a failed or restarted session, verify coordinates with the machine idle before using `FILAMENT_FORCE_Z_ACK CONFIRM=1`. This acknowledgement does not move the printer. On job exit, cleanup only subtracts the owned correction if the origin still matches.

[Configuration](CONFIGURATION.md) · [Free-air diagnosis](DIAGNOSTIC.md) · [Protection](PROTECTION.md) · [Events](EVENTS.md) · [Acceptance](TESTING.md)
