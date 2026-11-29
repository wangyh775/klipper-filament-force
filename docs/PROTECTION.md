# Independent safety protection

English | [简体中文](PROTECTION.zh-CN.md) · [Home](../README.md)

> Current v0.2; diagrams are schematic, hardware qualification outstanding.

These protections address unreliable monitoring and unsafe recovery state, not additional jam detectors. Hard force overload: [Jam detection](JAM_DETECTION.md).

```mermaid
flowchart TD
 A["250 ms watchdog"] --> B{"Enabled and live printing?"}
 B -->|yes| C{"Stream / baseline / fault or Z unsafe?"}
 C -->|yes| D["Generation-owned protection request"]
 D --> E{"Pause acknowledged?"}
 E -->|yes| F["Fault lockout; inspect"]
 E -->|no / deadline| G["Klippy shutdown request"]
```

Watchdog runs when enabled and actually printing; acknowledged pause exempt, explicit suppression only in MONITORING outside recovery. Live printing is not exempt merely because recovery macro runs. Detect stale stream 2 s, missing baseline after eligible E 3 s, unresolved Z ownership and pending-recheck bypass. Repeated invalid windows separately queue protection. If pause waits on mutex and printing continues, escalate at sensor_timeout_s; failed pause acknowledgement requests shutdown. Generation guards isolate stale callbacks. No hardware real-time stop guarantee.

## Sample and baseline qualification

Reject nonfinite/nonadvancing timestamps and samples older than sample_max_age_s or >0.1 s ahead of estimated MCU print time when available. Host monotonic time measures delivery age. Stable idle baseline needs ≥5 samples, duration ≥baseline_time, span ≤baseline_max_span_g, adjacent gap ≤0.1 s. Violations reset. Completed E window requires count ≥window_min_samples, gap ≤window_max_sample_gap_s, observed span + poll interval + sample_max_age_s ≥ E-window duration. Conservative coverage, not exact motion synchronization. Gap >0.05 s breaks hard dwell. Invalid windows clear evidence, freeze learning/verification; confirm_windows consecutive invalid windows queue protection. Empty windows produce no score. Baseline timeout bounds but does not remove blind interval.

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
