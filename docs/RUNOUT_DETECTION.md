# Runout and feed-loss detection

English | [简体中文](RUNOUT_DETECTION.zh-CN.md) · [Home](../README.md)

> Current v0.2; diagrams are schematic, hardware qualification outstanding.

## Statistical LOW

Separate per-tool global model across E speeds; use qualified forward-E features, not speed-bin HIGH thresholds. A low force can mean runout, slipping feed or loss of load, not a unique cause.

$$D=\min(r\mu_g,D_{\max}),\qquad \mathrm{LOW}\iff \mu_g\ge\delta\ \land\ x_k\le D$$

Below mean floor δ, LOW is disabled. r=drop_ratio 0.35, Dmax=runout_max_level_g 80 g, δ=min_delta_g 15 g. At μg=500 g, D=80 g; a drop to 150 g alone is not LOW. Global history matures at 5 and holds 16. LOW uses pre-update reference. Default three eligible LOW classifications confirm; HIGH maps to NONE for the global confirmation and resets streak. Shared qualification, skips and gap rules apply. LOW also gates learning. Runout emits runout_detected, executes optional runout_gcode, requests fault pause, not auto JAM diagnosis/recovery.

```mermaid
flowchart TD
 A["Qualified E window"] --> B{"Global reference mature?"}
 B -->|no| C["Admit if permitted"]
 B -->|yes| D{"LOW?"}
 D -->|yes| E["Increment LOW streak"]
 E --> F{"Count reached?"}
 F -->|yes| G["runout_detected / fault pause"]
 F -->|no| A
 D -->|no| H["Reset streak; learn if permitted"]
```

## On-demand filament presence check

FILAMENT_FORCE_CHECK_SPIKE performs explicit retract/prime. Presence indicator: max(|Fpeak−F1|, |F2−F1|) ≥ probe_spike_g, where F1 is post-retract and F2 final. This is an active heuristic, not continuous rebound detection or proof of flow. It commands motion; use only after safe clearance, temperature and operator verification. FILAMENT_FORCE_TEST_RUNOUT is a separate supervised test.

```ini
drop_ratio: 0.35
runout_max_level_g: 80.0
min_delta_g: 15.0
confirm_windows: 3
recover_windows: 2
probe_retract_mm: 3.0
probe_extra_prime_mm: 0.2
probe_spike_g: 50.0
probe_feedrate: 30.0
```

[Model](FORCE_MODEL.md) · [Jam detection](JAM_DETECTION.md) · [Fault lifecycle](RECOVERY.md)
