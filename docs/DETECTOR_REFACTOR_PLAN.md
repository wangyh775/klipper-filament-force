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
