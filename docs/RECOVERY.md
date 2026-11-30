# Diagnosis & recovery

English | [简体中文](RECOVERY.zh-CN.md) · [Home](../README.md)

> Reference: integrated v0.2 (#6/#7); diagrams are schematic. Automatic diagnosis, resume and Z compensation are opt-in and have not been qualified on hardware.

![Fig. 5. Both jam sources share one diagnosis path.](media/en/05-strategies.svg)

*Fig. 5. Both jam sources share one diagnosis path.*
Core pauses before the weak preparation hook `FILAMENT_FORCE_JAM_ACTION`. Custom hook receives TOOL, SOURCE, FORCE_G, E_SPEED, TARGET, FIRST_LAYER. Only after a safe machine-specific park and M400 may it issue `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`. Default grants no clearance. `FILAMENT_FORCE_CONFIRMED_JAM_ACTION` handles repeated high free-air resistance and defaults to a paused message; adds DIAG_MEAN_G, DIAG_PEAK_G, RESULT. Runout remains separate.

![Fig. 6. Physical interpretation; not proof of flow.](media/en/06-free-air.svg)

*Fig. 6. Physical interpretation; not proof of flow.*

One finite native G1 E uses the inherited tare and frozen printing model with independent distance windows and shared strategies. No learning. Distance defaults to zero (refuse motion), speed to 3 mm/s. Hard-force dwell is shared, publishes a force-limit event immediately and retains pause after drain; PAUSE cannot revoke queued G1. Healthy force does not prove flow.

## Online correction

`z_adjust_first_layers` counts eligible layers starting at layer 1. Absolute force
uses the fixed step, default +0.05 mm. Statistical HIGH can use a measured
force-to-gap slope or the fixed step. Both share three adjustments and +0.15 mm
per job. Once the scheduled offset takes effect, the original printing detector
collects fresh evidence. A repeated jam with no available correction goes to
fault pause. Job cleanup removes the plugin's offset when the origin matches.

## Diagnosis and recovery conditions

Free-air diagnosis uses the printing detector's force threshold, dwell and
statistical rules. Its independent default confirmation needs three valid 7 mm
windows. A compatible result requires enough healthy trusted windows, the same
active tool, matching speed and temperature, and a drained move. Early-layer
faults wait for manual recovery. A later-layer incident can resume with tested
macros and explicit auto-resume enabled. The ordinary automatic resume budget
defaults to 10 attempts per job.
