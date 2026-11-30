# Independent safety protection

English | [简体中文](PROTECTION.zh-CN.md) · [Home](../README.md) · [System architecture](ARCHITECTURE.md)

> Current v0.2; diagrams are schematic, hardware qualification outstanding.

These protections address unreliable monitoring and unsafe recovery state, not additional jam detectors. Hard force overload: [Jam detection](JAM_DETECTION.md).

![Independent watchdog and safety escalation](media/en/protection-flow.svg)

Watchdog runs when enabled and actually printing; acknowledged pause exempt, explicit suppression only in MONITORING outside recovery. Live printing is not exempt merely because recovery macro runs. Detect a stale stream (2 s), a lost qualified tare, unresolved Z ownership and pending-recheck bypass. Repeated invalid windows separately queue protection. If pause waits on mutex and printing continues, escalate at sensor_timeout_s; failed pause acknowledgement requests shutdown. Generation guards isolate stale callbacks. No hardware real-time stop guarantee.

## Sample and baseline qualification

Reject nonfinite/nonadvancing timestamps and stale samples. A hot tare requires at least five samples covering `tare_duration`, a span within `baseline_max_span_g` and gaps within `window_max_sample_gap_s`. A completed E window also checks sample count, maximum gap and coverage. Invalid windows clear evidence and freeze learning and recovery verification. A gap exceeding the permitted interval breaks hard-force dwell.

The arithmetic mean of qualified idle samples establishes the force reference:

$F_0=\frac1{n_0}\sum_{i=1}^{n_0} F_i,\qquad \max(F_i)-\min(F_i)\le B_0$

$B_0$ is baseline_max_span_g (default 100 gf). Lock the qualified hot reference in `PRINT_START` before the first positive print E. If estimated MCU print time is available, estimated time minus sample time must be within $[-0.1,\text{sample\_max\_age\_s}]$ s. Host delivery timing is independent; do not directly subtract the two clocks.

```ini
sensor_timeout_s: 2.0
sample_max_age_s: 1.0
window_max_sample_gap_s: 0.05
window_min_samples: 5
tare_duration: 1.0
baseline_max_span_g: 100.0
confirm_windows: 3
diagnostic_max_sample_gap_s: 0.05
diagnostic_shutdown_on_limit: False
```

Within [filament_force]. A continuous diagnostic force trip emits `diagnosis_force_limit`. The job remains paused while submitted motion drains. `diagnostic_shutdown_on_limit` applies to legacy stationary qualification. Sensor fault publishes sensor_fault and recovery_failed transition best effort. Inspect protection_fault, sensor_last_sample_age_s, window_quality, invalid_windows. No automatic recovery from protection faults. Resolve sensor wiring, timestamps, tare and coordinates before supervised recovery. Z ledger and pre-resume baseline: [Recovery](RECOVERY.md).
