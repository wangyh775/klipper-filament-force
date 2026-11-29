# Independent safety protection

English | [简体中文](PROTECTION.zh-CN.md) · [Home](../README.md) · [System architecture](ARCHITECTURE.md)

> Current v0.2; diagrams are schematic, hardware qualification outstanding.

These protections address unreliable monitoring and unsafe recovery state, not additional jam detectors. Hard force overload: [Jam detection](JAM_DETECTION.md).

![Independent watchdog and safety escalation](media/en/protection-flow.svg)

Watchdog runs when enabled and actually printing; acknowledged pause exempt, explicit suppression only in MONITORING outside recovery. Live printing is not exempt merely because recovery macro runs. Detect stale stream 2 s, missing baseline after eligible E 3 s, unresolved Z ownership and pending-recheck bypass. Repeated invalid windows separately queue protection. If pause waits on mutex and printing continues, escalate at sensor_timeout_s; failed pause acknowledgement requests shutdown. Generation guards isolate stale callbacks. No hardware real-time stop guarantee.

## Sample and baseline qualification

Reject nonfinite/nonadvancing timestamps and samples older than sample_max_age_s or >0.1 s ahead of estimated MCU print time when available. Host monotonic time measures delivery age. Stable idle baseline needs ≥5 samples, duration ≥baseline_time, span ≤baseline_max_span_g, adjacent gap ≤0.1 s. Violations reset. Completed E window requires count ≥window_min_samples, gap ≤window_max_sample_gap_s, observed span + poll interval + sample_max_age_s ≥ E-window duration. Conservative coverage, not exact motion synchronization. Gap >0.05 s breaks hard dwell. Invalid windows clear evidence, freeze learning/verification; confirm_windows consecutive invalid windows queue protection. Empty windows produce no score. Baseline timeout bounds but does not remove blind interval.

The arithmetic mean of qualified idle samples establishes the force reference:

$F_0=\frac1{n_0}\sum_{i=1}^{n_0} F_i,\qquad \max(F_i)-\min(F_i)\le B_0$

$B_0$ is baseline_max_span_g (default 100 gf). Establish and lock the reference after arming and before the first eligible forward E; do not retare under printing load. If estimated MCU print time is available, estimated time minus sample time must be within $[-0.1,\text{sample\_max\_age\_s}]$ s. Host delivery timing is independent; do not directly subtract the two clocks.

```ini
sensor_timeout_s: 2.0
sample_max_age_s: 1.0
window_max_sample_gap_s: 0.05
window_min_samples: 5
baseline_time: 0.15
baseline_max_span_g: 100.0
baseline_timeout_s: 3.0
confirm_windows: 3
diagnostic_max_sample_gap_s: 0.05
diagnostic_shutdown_on_limit: True
```

Within [filament_force]. Diagnostic cap requests host shutdown by default, not guaranteed instantaneous motion stop. Sensor fault publishes sensor_fault and recovery_failed transition best effort. Inspect protection_fault, sensor_last_sample_age_s, window_quality, invalid_windows. No automatic recovery from protection faults. Resolve sensor wiring, timestamps, tare and coordinates before supervised recovery. Z ledger and pre-resume baseline: [Recovery](RECOVERY.md).
