# Unified jam diagnosis and bounded recovery

[简体中文](DIAGNOSTIC.zh-CN.md) | English

## Design contract (experimental)

Keep the existing per-speed-bin force model, statistical confirmation and independent hard-force threshold. No new rebound detector, periodicity algorithm, free-air training model or automatic PA tuning.

Both statistical HIGH and absolute-force trips (and persistent model-validation mismatch) enter the same JAM workflow. A hard trip is urgent evidence of overload, not proof of a nozzle obstruction. Stop the print before diagnosing. Runout retains its existing independent pause path.

Two weak G-code strategies:
- `FILAMENT_FORCE_JAM_ACTION`: pre-diagnosis pause/park/clearance preparation. Preserve the existing name and parameters; add SOURCE and E_SPEED. Default is a no-op after core fault-pause acknowledgement; it does not invent a park location. Core enforces pause even if an overridden macro omits it.
- `FILAMENT_FORCE_CONFIRMED_JAM_ACTION`: after repeatable high free-air resistance, leave the job paused and report by default. Custom actions may notify or perform independently validated cleanup; must not resume the job directly.

The first strategy must return with the nozzle clear of the bed and print, all axes safely positioned, and waste safely collected. For unattended diagnosis it must explicitly signal clearance using `FILAMENT_FORCE_DIAG_READY CLEARANCE=1` after M400. The default does not grant clearance. Manual `FILAMENT_FORCE_DIAGNOSE CLEARANCE=1` remains available.

![Shared diagnosis path](media/en/05-strategies.svg)

![Free-air interpretation](media/en/06-free-air.svg)

## State machine

```mermaid
flowchart TD
 A["Confirmed print jam"] --> B{"Eligible early-layer correction?"}
 B -->|yes| C["Apply online Z correction"]
 C --> D["Detect again after execution"]
 B -->|no| E["Pause and verify clearance"]
 E --> F{"Same detector in free air"}
 F -->|abnormal or insufficient| G["Stay paused"]
 F -->|compatible| H["Check layer and recovery eligibility"]
```


MONITORING → PREPARING → WAITING_DIAGNOSIS → DIAGNOSING → CONFIRMED_JAM / WAITING_RECOVERY / FAILED.

With opt-in automatic recovery, WAITING_RECOVERY → RESUMING → VERIFYING → MONITORING or FAILED. No diagnostic or recovery samples train the normal model. Reset transient recovery state on cancellation, completion, new job, or shutdown. Preserve hard-force protection during printing and model-free force protection during the finite native move. Only one diagnostic per incident. Cap and count automatic retries per job; re-arm only after consecutive healthy windows. Unknown layer, unlearned speed, unstable baseline, missing samples, temperature change, or invalid recovery conditions never authorize automatic resumption.

## Diagnosis

One explicitly qualified finite native G1 E move inherits the job tare.
Independent calculators reuse the frozen shared model, hard-force and statistical
strategies. No diagnosis data trains the model. Untrusted/missing references
cannot authorize recovery. Distance defaults to zero (refuse motion); speed
is configurable or matched up to the ceiling. Force limit publishes immediately
and remains paused after drain; ordinary PAUSE does not cancel native G1.
The distance requires hardware worst-case qualification, and the timeout is
an evidence deadline, not a cancellation mechanism.

Sample coverage must span the entire move. Score any remaining partial distance
window before authorizing recovery. An abnormal or unqualified tail keeps the
job paused. Failed automatic verification preserves a valid job tare so the
operator can still perform a supervised manual recovery.

## Online Z correction and recovery

In the first N layers, sustained absolute force uses the fixed step.
Statistical HIGH can select force-error or fixed correction. The default
fixed step and per-step cap are +0.05 mm. Both paths share three corrections
and +0.15 mm per job. Once the queued offset has executed, the existing
printing detector collects new evidence. A further jam with no remaining
correction goes to fault pause. The subsequent floating diagnosis uses the
same thresholds and confirmation rules with a frozen model. Early-layer
faults wait for manual recovery. Later layers may use opt-in automatic resume.

## Validation

Test both original trip sources, both strategy hooks, missing clearance, no learned model, high/low/mixed/no-sample diagnosis, capped attempts, verification timeout, cancel/restart, stale callbacks and preservation of learned histories. Verify the sign, axis limits, execution and cleanup of online Z offsets on the machine. Hardware qualification is required before enabling unattended actions. Keep defaults conservative. The v0.2 integration is in PR #6 (including PR #7). Automatic diagnosis requires explicit safe-park acknowledgement, and automatic recovery requires an explicit tested resume_gcode or custom resume action. See README, configuration comments and the PR for validation status before enabling options.

Reset the consecutive retry budget after a sustained healthy run (default 60 s), retaining a separate per-job total. See [event protocol](EVENTS.md).

## Z correction transaction

Check the layer, homing and Z limits before journaling intent. Submit the
native `SET_GCODE_OFFSET`, verify the origin, and commit once the motion clock
reaches the end of that move. Preserve an unresolved ledger on ambiguity.
Job cleanup subtracts only the owned offset when the origin still matches.

[Configuration](CONFIGURATION.md) · [Recovery](RECOVERY.md) · [Events](EVENTS.md)
