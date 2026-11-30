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

## Stage D — native continuous G-code extrusion

The experimental custom Kalico motion backend has been withdrawn. No custom
firmware is required. One explicitly qualified finite native relative G1
extrudes continuously with the speed and flow overrides temporarily at 100%;
SAVE_GCODE_STATE/M400/RESTORE_GCODE_STATE MOVE=0 preserve the logical state.

Diagnostic evidence inherits the incident tare, uses MCU-timestamped E position,
shared frozen model and independent strategy instances. All complete windows
through the end of the move are scored, and late anomalies revoke provisional
health. Hard force remains active until the transaction drains. Events contain
the commanded distance, window evidence and immediate_cancel_supported=false.

A native G1 cannot be reliably cancelled by PAUSE. The entire specified
distance may execute after an anomaly. The timeout is an evidence/recovery
bound, not a motion cancellation deadline. The default diagnostic_max_extrusion
is zero (no movement); set a positive value only after qualifying worst-case
remaining extrusion on the machine. Insufficient distance for the configured
confirmation windows fails closed. Do not reduce safety or detection settings
merely to fit the travel budget. Auto diagnosis and auto recovery remain opt-in.
The controller waits for native motion to drain before considering recovery.
An undrained queue is an independent safety fault. No changes to Kalico main.
First-layer automatic recovery remains forbidden with Z correction disabled.

No physical qualification has been performed. Multi-section CFG and broader
strategy/model registration remain later work.


## E/F — force limit event and optional scoped CFG

The first diagnostic absolute-force trip emits diagnosis_force_limit once,
including the trace, limit, progress, commanded distance and explicit
non-cancellability. The final diagnosis_result remains the terminal event.
The Moonraker bridge registers both; no Monitor coupling.

Optional sections route existing typed configuration values through the
original Klippy readers. Duplicate flat/scoped values are rejected.
The diagnostic statistical section overrides only its own decision parameters;
unset values inherit live primary settings. Diagnostic absolute limits and
dwell may only tighten the primary values. Feature extraction and model
settings stay shared; same effective primary settings preserve fingerprints.
The original calibration save operation uses the section where the force
limit was specified. Native G1 distance and speed are independently configurable.


## G — runtime factory wiring and conservative fusion

Primary and diagnostic strategy instances now use the same runtime factory
registries. Model registry entries create read-only source adapters, not
independently persisted models. The original speed-bin learning and storage
continue unchanged. Diagnostic window scoring uses WindowStrategyGroup:
any confirmed HIGH/LOW wins, HIGH takes precedence, all strategies must
provide trusted health before recovery. The only shipped active window
strategy remains statistical_force. Arbitrary CFG-selected third-party
algorithms and model-specific training/serialization/verification are
not yet supported; new plugins must be integrated into those paths before
automatic recovery can rely on them.


## H — targeted fault review

- Model-free hard-force evaluation continues when E history is missing or
  nonfinite; statistical scoring fails closed.
- Native G-code transaction restores overrides after a temperature-related
  context failure if the same fault/job/tool owns the saved state; never
  restore state into a different job.
- Manual fault resume retains the valid job tare and requires a fresh sensor;
  if the reference is lost, remain paused rather than re-taring a loaded
  nozzle. Existing physical clearance and operator correction still required.
- Software tests cannot certify physical stopping, force margins, or actual
  flow. Hardware qualification is still required.

## I — current bilingual user documentation

README, configuration reference, native events, diagnostic design and recovery
handbook now describe native continuous G-code and scoped CFG. Historical review
reports remain historical. No firmware modification or hardware validation.
