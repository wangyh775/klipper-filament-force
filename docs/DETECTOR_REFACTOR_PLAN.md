# Detector refactoring — staged implementation

Stage 1 introduces an explicit job-scoped hot software tare. Existing CFGs
continue to use automatic software tare; manual mode requires a qualified
`FILAMENT_FORCE_TARE CONFIRM=1` before effective print extrusion.
The command never changes the probe calibration. Confirm safe clearance and
absence of abnormal residual extrusion load before invoking it. The command
checks hotend readiness, queue, position, sample coverage and stability.

The legacy diagnosis and resume paths are **not yet converted** to shared tare.
Do not enable automatic diagnosis for qualification of the new tare until that
integration is implemented. Existing model format and admission are unchanged.
No new model fingerprint fields are introduced in this stage.

Next stages:
- Separate runtime strategy instances from shared model references; preserve
  existing first-stage statistical learning, score ordering and model format.
- Replace pulse diagnosis with bounded continuous extrusion; prove stop and
  queue behavior before changing the shutdown default. Inherit the same tare.
- Add multiple CFG sections with legacy compatibility and parameter overlays.
- Keep first-layer recovery gate, emit diagnostics and trace via Moonraker;
  no Monitor dependency. Qualify on hardware before enabling automatic motion.

## Stage 2 — strategy contracts

- Primary hard-force and statistical evaluation now use strategy objects.
- The original writable tool book and model persistence remain authoritative.
- Diagnostic sessions have an independent window, hard dwell, confirmation and
  healthy streak, and a frozen snapshot of the shared model's existing history.
  Pending or unlearned references cannot provide diagnostic health evidence.
- Registry contracts are Python-level only; CFG registration and overrides are
  not yet connected. Diagnostic motion still uses the legacy pulse path.
- The primary book remains the legacy compatibility facade for learning and
  confirmation; no new model is trained in a diagnostic session.

## Stage D — continuous evidence and execution integration (backend blocked)

The production diagnostic command now requires an extra named
`filament_force_motion` with version-1 `ContinuousMotionBackend` capability.
No backend is shipped in this commit. Without it the command remains paused,
reports an inconclusive diagnosis and submits no motion. This is deliberate:
Kalico's ordinary pure-E junctions do not preserve continuous velocity and
its current XYZ drip API is not an extruder cancellation API.

The new evidence path uses MCU-timestamped commanded E position, shared incident
software tare, the independent DetectorSession, distance windows and frozen
model. It emits window/trace telemetry and stops on qualified evidence, stale
sensor, context change, total/timeout bounds or force limit. It retains legacy
pulse-named status fields as aliases for window evidence. Default diagnostic
shutdown is false; un-drained backend motion is an independent escalation.
The automatic recovery pre-check validates the inherited reference rather than
retaring. Manual resume and multi-section configuration remain later work.

Do not enable or deploy this draft for actual diagnostic motion. A separately
implemented and bench-qualified E backend, coordinate reconciliation, actual
stop-latency/queue tests and end-to-end tests are required before merge.
