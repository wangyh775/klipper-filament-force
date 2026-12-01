# Free-air diagnosis and recovery

[简体中文](DIAGNOSTIC.zh-CN.md) | English · [Home](../README.md)

After a fault pause, diagnosis uses the same detector to see whether high resistance persists with the nozzle clear. Add `[filament_force_diagnostic]` to enable it. Automatic initiation and automatic resume are separate permissions.

![Small gap, compatible free-air load and persistent resistance](media/en/06-free-air.svg)

## Pause ownership and clearance

The plugin confirms that it owns the pause before running the preparation action. Authorize clearance after verified parking and a clear waste path. The default action prompts the operator and retains the pause. Diagnosis requires the same tool, temperature and job tare, and freezes the model. See the [reference manual](CONFIGURATION.md#g-code-macros) for hooks and commands.

## One continuous extrusion

![Pause, clearance, one G1, windows and final partial segment](media/en/free-air-diagnosis-timing.svg)

One bounded native G1 E provides continuous evidence. Distance must cover at least `detection_length × max(confirm_windows, healthy_windows)` with allowance for usable travel. Evidence covers the start, middle and end, including the final partial segment. A force-limit trip or evidence timeout blocks recovery. Ordinary PAUSE cannot reliably cancel the queued extrusion, which drains while the pause is retained.

## Diagnostic outcomes

![Free-air outcomes lead to a retained pause or recovery checks](media/en/diagnosis-outcomes.svg)

| Outcome | Action |
|---|---|
| Repeated high resistance | Run the confirmed-jam action and keep the print paused. |
| Low, mixed or unqualified evidence | Keep paused for manual inspection of filament and sensing. |
| Absolute force limit | Publish the limit event and retain the pause after the motion drains. |
| Compatible with a trusted reference | Evaluate resume eligibility. Observe actual flow separately. |

Runout and protection use their own paths. A persistent model mismatch can cause a conservative pause, and a pending reference cannot authorize automatic recovery.

## Manual and bounded automatic recovery

- **Manual.** Resolve the cause, then use `FILAMENT_FORCE_RESUME` for the plugin-owned pause. The job tare, current tool and fresh samples must still qualify. Normal pauses use native resume.
- **Automatic.** Opt in with `auto_resume_enabled`. The result, speed reference, tool, temperature, ownership, qualified action and budgets must permit resume. Unknown layers and `manual_recovery_layers` require manual handling. The pre-resume stationary capture lasts 0.8 s to check drift, motion and coverage while preserving the job tare.
- **Verification.** Confirm actual resumed printing, then verify healthy windows against the frozen model. Defaults require three healthy windows in 60 s. Consecutive and per-job budgets are independent and include failures. Eligible repeated HIGH may re-enter diagnosis. LOW, timeout, inadequate evidence or action failure returns to a fault pause.

See the [user guide](USER_GUIDE.md) for operation and the [diagnostic section](CONFIGURATION.md#filament_force_diagnostic) for options.
