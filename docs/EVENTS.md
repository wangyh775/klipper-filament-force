# Public event protocol (schema 1)

[English](EVENTS.md) | [简体中文](EVENTS.zh-CN.md)

Filament Force is a standalone Klippy extra. Event production, local pause and recovery do not depend on Moonraker or any event consumer. Three interfaces are available: native Klippy events, the standard Moonraker object status journal, and optional named Moonraker notifications. The optional component only subscribes and broadcasts; it does not execute printer commands, route messages to external services or require an external process.

## Optional native Moonraker notifications

```bash
cd ~/klipper-filament-force
./install.sh ~/klipper --moonraker-dir ~/moonraker
```

Use the actual Klipper/Kalico and Moonraker checkout paths. The installer links a standalone component into moonraker/components, without modifying core source or automatically editing configuration. Add the section below to moonraker.conf and restart Moonraker while the printer is idle. If the component is not wanted, omit the option and section.

```ini
[filament_force_events]
```

```bash
sudo systemctl restart moonraker
```

Connect to the standard /websocket endpoint (normally port 7125), authenticate according to the server policy, and listen for these JSON-RPC notifications. No client-specific registration or subscription is required for the named notifications. The component registers notifications with Moonraker's register_notification API and uses a single internal objects subscription; it preserves the original payload.

| Klippy | Moonraker | Meaning |
|---|---|---|
| `filament_force:jam_detected` | `notify_filament_force_jam_detected` | Suspected jam |
| `filament_force:runout_detected` | `notify_filament_force_runout_detected` | Low force / feed fault |
| `filament_force:diagnosis_result` | `notify_filament_force_diagnosis_result` | Free-air diagnosis result |
| `filament_force:diagnosis_force_limit` | `notify_filament_force_diagnosis_force_limit` | Diagnostic absolute-force trip; remains paused |
| `filament_force:jam_confirmed` | `notify_filament_force_jam_confirmed` | Repeated high resistance |
| `filament_force:z_adjusted` | `notify_filament_force_z_adjusted` | Applied Z correction |
| `filament_force:recovery_started` | `notify_filament_force_recovery_started` | Resume acknowledged |
| `filament_force:recovery_verified` | `notify_filament_force_recovery_verified` | Healthy verification windows |
| `filament_force:recovery_failed` | `notify_filament_force_recovery_failed` | Recovery or protection failed |
| `filament_force:sensor_fault` | `notify_filament_force_sensor_fault` | Sensor or baseline fault |
| `filament_force:pause` | `notify_filament_force_pause` | Owned fault pause acknowledged |
| `filament_force:resume` | `notify_filament_force_resume` | Owned fault resume acknowledged |

## Example: jam notification

Synthetic example, not real printer measurements. Both jam_detected and jam_confirmed carry the original incident force window (the latter has window_event_id and diagnostic window statistics; window is null if the original snapshot is no longer available).

```json
{
  "jsonrpc": "2.0",
  "method": "notify_filament_force_jam_detected",
  "params": [
    {
      "schema": 1,
      "boot_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "seq": 12,
      "event_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa:12",
      "incident_id": null,
      "kind": "jam_detected",
      "host_monotonic_s": 1200,
      "filename": "example.gcode",
      "source": "hard",
      "force_g": 4200,
      "tool": 0,
      "layer": 1,
      "e_speed_mm_s": 2.5,
      "target_c": 400,
      "detection_length_mm": 7,
      "absolute_limit_g": 4000,
      "window": {
        "clock": "mcu_print_time",
        "start_time": 100,
        "duration_s": 0.2,
        "sample_count": 3,
        "returned_count": 3,
        "downsampled": false,
        "force_ref_g": 100,
        "columns": [
          "t_s",
          "force_g"
        ],
        "samples": [
          [
            0,
            520
          ],
          [
            0.1,
            4300
          ],
          [
            0.2,
            4320
          ]
        ],
        "windows": []
      }
    }
  ]
}
```

The window contains calibrated force (gf), not raw ADC counts; samples include possible travel/idle. It is a bounded pre-handler trace, not the exact scoring accumulator or a precise trip cutoff. Min/max bucket downsampling preserves extrema but is lossy. Default 30 s / at most 512 output points, up to 40000 retained samples, 32 recent window summaries. The MCU print-time relative sample timestamps and host monotonic window/event timestamps must not be directly subtracted.

## Status subscription and history

```json
{"jsonrpc":"2.0","method":"printer.objects.subscribe","params":{"objects":{"filament_force":["events"]}},"id":1}
```

The above works with unmodified Moonraker even without the optional component. Use printer.objects.query or GET /printer/objects/query?filament_force=events for a snapshot. Klippy native listeners may register printer.register_event_handler('filament_force:jam_detected', handler), receiving one dictionary. Native listeners must be nonblocking.

```ini
[filament_force]
# ... existing settings
event_enabled: True
event_window_s: 30.0
event_max_points: 512
```

## Event catalog discovery

Consumers can read the optional producer-side `event_manifest` field through ordinary Moonraker status query/subscription. It describes currently declared event kinds even before their first occurrence, with severity as metadata. No consumer-specific dependency is required. With `event_enabled` false the catalog is empty. The event journal, event IDs and native notifications are unchanged. When introducing a new event, declare it in `EVENT_SEVERITIES` if advance discovery is desired; otherwise consumers may discover it from the journal when it occurs.

```bash
curl -s 'http://127.0.0.1:7125/printer/objects/query?filament_force=event_manifest,events'
```

```json
{"schema":1,"events":{"pause":{"severity":"warning"},"resume":{"severity":"info"}}}
```

The example is an excerpt of the catalog, not an emitted event or a status of printer motion.

## Delivery semantics

The component broadcasts the retained initial snapshot and subsequent journal updates, deduplicated by boot_id and seq in the current Moonraker process. Reconnect to the same process does not re-broadcast previously seen events; a Moonraker restart may replay the last 16 events. Consumers should deduplicate using event_id and can query retained history after connecting. Initial detection has incident_id=null, later events refer to its event_id. A sequence gap can be logged but discarded data cannot be recovered. This is best-effort broadcast, not a durable queue, per-client ACK or exactly-once transport. The journal is finite and resets with Klippy; disconnects, shutdowns and long outages may lose events. Local protection never waits for notification delivery.

Klipper/Moonraker API integration and actual broadcast latency require testing on the target printer. The supplied automated tests simulate Moonraker's component API; no physical printer motion is involved.

Pause/resume events include pause_id, pause_owner, pause_reason, pause_incident_id, pause_phase, pause_requested, pause_acknowledged, resume_acknowledged, resume_mode and print_state. Native PAUSE/RESUME states are unchanged; see [independent pause/resume](RECOVERY.md).


![Synthetic pre-trip trace; not measured data](media/en/11-trace.svg)

## Field reference and snapshot semantics

| Field | Type | Meaning |
|---|---|---|
| schema, seq | integer | Version 1, increasing boot-local counter |
| boot_id, event_id, kind, filename | string | Boot identity, source ID, event name, original filename |
| incident_id | string/null | Parent detection ID, null for initial event |
| host_monotonic_s | number | Host-local monotonic seconds |
| source | string | band, hard, model_validation, watchdog (sensor fault) |
| layer | integer/null | Known slicer layer, if available |
| tool | integer | Active tool; -1 is default/unknown |
| force_g | number | Window level for band/model_validation; absolute baseline-relative trigger reading for hard, not necessarily peak |
| e_speed_mm_s, detection_length_mm | number | Incident commanded E speed (0 if unknown), window length |
| target_c, absolute_limit_g | number | Original target °C, configured absolute limit gf |
| window.clock, window.columns | string, array | MCU print-time clock, [t_s, force_g] |
| window.start_time, window.force_ref_g | number/null | MCU time origin and locked reference |
| window.duration_s, sample_count, returned_count, downsampled | number, integer, integer, boolean | Observed trace span and retained/transmitted counts |
| window.samples | array of pairs | Relative seconds and signed calibrated gf, not baseline-subtracted |
| window.windows | array of objects | Recent window summaries: host_monotonic_s, duration_s, e_speed_mm_s, force_g, bin, short_bead; scoring fields mean_g, stdev_g, z_score, anomaly, learned may be absent |
| result, reason | string | Diagnosis result or covered failure reason |
| diagnostic_speed_mm_s, extruded_mm | number | Diagnostic command speed and commanded E total |
| pulse_means_g, pulse_peaks_g | array of numbers | Legacy field names; valid continuous distance-window statistics |
| reference_compatible | boolean | Reference/speed gate, not full recovery eligibility |
| step_mm, total_mm | number | Applied offset increments, mm |
| attempts | integer | Consecutive recovery attempts |
| before_z_score, after_z_score, improvement | number/null | Normalized metrics, may be null or outside 0–1 |

Snapshot is generated in the host fault callback, not at the precise sensor threshold timestamp; it can include samples later than the triggering sample. Window summaries have a separate 32-entry retention, not necessarily the same 30 s. Do not correlate host and MCU clocks by subtraction. Observers must be nonblocking; no network, disk or actuation in native event listeners. External consumer delivery is separate. Inspect live status as well; event delivery is best effort.

[Complete synthetic fixture](examples/jam-event.json) for integration testing (no physical fault or actual recorded data).

## Continuous diagnostic events

The first force trip emits diagnosis_force_limit once, carrying force_g,
force_limit_g, extruded_mm, commanded_extrusion_mm, diagnostic_window,
action=remain_paused and immediate_cancel_supported=false. The terminal
diagnosis_result includes window means/peaks and a bounded trace. Legacy
pulse_* fields remain aliases. This is not confirmation of motion cancellation.

## Protection and transition reliability

sensor_fault is emitted for stale stream, missing baseline or repeated invalid windows. Fields include reason, source=watchdog, sensor, tool, sensor_last_sample_age_s, baseline_locked, bounded window. A standalone fault starts its own incident; during recovery retain linkage. recovery_failed includes previous_state and is emitted entering FAILED or on changed reason through the failure helper; identical transitions are deduplicated. A sensor_fault and recovery_failed describe separate facts. Event input, returned event and status are deep copied; observer exceptions never gate local pause. Shutdown telemetry is best effort. No dependency on external Monitor/Hermes.
