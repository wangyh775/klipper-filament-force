<p align="center">
  <img src="docs/media/logo.svg" width="108" alt="filament_force">
</p>
<h1 align="center">filament_force</h1>
<p align="center"><strong>Load-cell-based FDM extrusion fault detection and recovery</strong></p>
<p align="center">Klipper · Kalico · Moonraker</p>
<p align="center">
  <a href="https://github.com/wangyh775/klipper-filament-force/actions/workflows/test.yml"><img src="https://github.com/wangyh775/klipper-filament-force/actions/workflows/test.yml/badge.svg?branch=main" alt="CI (main)"></a>
  &nbsp; <a href="LICENSE">GPL-3.0-or-later</a>
</p>
<p align="center"><a href="README.zh-CN.md">简体中文</a> · <strong>English</strong></p>

Runs inside Klippy, with no MCU rebuild or external monitoring service required. Optional Moonraker event forwarding integrates with external consumers without coupling them to local protection.

## Features

<table>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/model.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.md#speed-bins-learning-and-persistence">Adaptive force model</a></strong></p><p>Speed bins, rolling learning and persistent profiles</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/jam.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.md">Dual jam detection</a></strong></p><p>Hard-force dwell and adaptive statistical HIGH</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/runout.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.md#statistical-low">Runout detection</a></strong></p><p>Global LOW and on-demand filament presence check</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/diagnosis.svg" width="26" height="26" alt=""> <strong><a href="docs/DIAGNOSTIC.md">Free-air diagnosis</a></strong></p><p>Check whether excessive resistance persists off the print</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/recovery.svg" width="26" height="26" alt=""> <strong><a href="docs/Z_ADJUSTMENT.md">Early-layer online Z correction</a></strong></p><p>Bounded lift, fresh evidence and an offset ledger</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/protection.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.md#independent-protection">Independent protection</a></strong></p><p>Sample health, watchdog and coordinate transaction guards</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/events.svg" width="26" height="26" alt=""> <strong><a href="docs/EVENTS.md">Native event interface</a></strong></p><p>Moonraker event catalog, optional forwarding and fault force traces</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/status.svg" width="26" height="26" alt=""> <strong><a href="docs/USER_GUIDE.md">Status and logs</a></strong></p><p>Model queries, learning logs and diagnostic status</p></td>
  </tr>
</table>

## System architecture

![01 System architecture — inputs, detection, fault handling and interfaces](docs/media/en/01-system.svg)

The hard-force and statistical detection paths converge on a shared fault lifecycle; event forwarding is observational and independent of local protection. See [system architecture](docs/ARCHITECTURE.md).

## Project structure

```text
.
├── src/
│   ├── filament_force/            # Klippy runtime package
│   │   ├── signal_core.py         # Force samples, baseline and features
│   │   ├── force_model.py         # Per-tool, per-speed learned references
│   │   ├── detection_pipeline.py  # Statistical scoring and coordination
│   │   ├── fault_controller.py    # Fault pause and action lifecycle
│   │   ├── diagnostic_controller.py
│   │   ├── recovery_controller.py
│   │   ├── protection_controller.py
│   │   └── ...                   # Policies, state, persistence and helpers
│   └── filament_force_events.py  # Optional Moonraker event component
├── filament_force.cfg
├── filament_force_z_adjust.cfg
├── filament_force_diagnostic.cfg
├── filament_force_recording.cfg
├── install.py                    # Installer
├── install.sh                    # Shell entrypoint
├── docs/
│   ├── ARCHITECTURE.md
│   ├── ARCHITECTURE.zh-CN.md
│   ├── CONFIGURATION.md
│   ├── CONFIGURATION.zh-CN.md
│   ├── ...                       # Other bilingual diagnosis, recovery and user guides
│   ├── examples/                 # Event payload examples
│   └── media/
│       ├── en/                   # English SVG diagrams
│       ├── zh-CN/                # Chinese SVG diagrams
│       └── icons/
├── tests/                        # Unit, integration and fault-injection tests
├── .github/workflows/            # CI
├── pyproject.toml
├── uv.lock
├── CHANGELOG.md
├── README.md
├── README.zh-CN.md
└── LICENSE
```

The Klippy package owns local sensing, detection, protection and recovery. The Moonraker component is an optional event bridge; it is not required for local fault handling. Configuration examples live at the repository root, while the bilingual algorithm, operation and integration references live under `docs/`.

## Documentation

<table>
  <tr>
    <td width="50%" valign="top"><p><strong>Installation and use</strong></p><ul><li><a href="docs/INSTALL.md">Installation</a></li><li><a href="docs/CONFIGURATION.md">Reference manual</a></li><li><a href="docs/USER_GUIDE.md">User guide</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>Architecture and detection</strong></p><ul><li><a href="docs/ARCHITECTURE.md">System architecture</a></li><li><a href="docs/JAM_DETECTION.md">Base detection and first jam</a></li></ul></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><strong>Correction and diagnosis</strong></p><ul><li><a href="docs/Z_ADJUSTMENT.md">Early-layer online Z</a></li><li><a href="docs/DIAGNOSTIC.md">Free-air diagnosis</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>Integration and archive</strong></p><ul><li><a href="docs/EVENTS.md">Event protocol</a></li><li><a href="CHANGELOG.md">Version and legacy CFG archive</a></li></ul></td>
  </tr>
</table>

## Quick start

Use compatible Klipper/Kalico and a calibrated load cell. Start with base monitoring for the first print.

Check that the active printer configuration includes `[virtual_sdcard]` for file printing and `[pause_resume]` for the default fault actions. Keep your existing sections and macros if they already provide these functions.

### 1. Install the extra

Run on the Klippy host as its service user:

```bash
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
```

Pass `~/kalico` for a Kalico checkout. Each install overwrites four CFG files in `~/printer_data/config` or the path selected with `--config-dir`. Changed originals are backed up as `.bak` files under `.filament-force-backup-*/` in that directory. Restore sensor settings, tare reference, model switches and other machine values before restarting.

### 2. Load base monitoring

The required base file disables learning, statistical jam detection, runout and persistence by default. Uncomment either or both optional includes for online Z adjustment and manual free-air diagnosis. Automatic resume is off. The installer leaves `printer.cfg` untouched. Remove old profile includes and avoid wildcards that enable optional sections.

Edit the key fields below and retain the remaining settings. Merge with existing machine settings if present, with one definition of this section. Use the name of your calibrated force sensor.

```ini
# filament_force.cfg
[filament_force]
sensor: load_cell_probe
extruder: extruder
continuous_detection: True
model_learning: False
sigma_jam: False
runout_detection: False
model_persistence: False
# oh_shit_force: <verified positive machine threshold, gf>
# tare_reference_g: <signed force measured below>
```

Add the include to the active `printer.cfg`:

```ini
[include filament_force.cfg]
# [include filament_force_z_adjust.cfg]
# [include filament_force_diagnostic.cfg]
# [include filament_force_recording.cfg]
```

For research capture, also set `enabled: True` in the fourth file. See [recording and integrity checks](docs/RECORDING.md).

Restart Klipper while idle and run `FILAMENT_FORCE_QUERY`. Check sensor readiness. The idle printer may show `armed=no`.

### 3. Complete machine calibration before the first print

#### 3.1 Verify the absolute jam force threshold (required)

`oh_shit_force` is the positive force limit relative to the tare zero (gf). It operates independently of statistical detection in the base profile. The 4000 gf default is not a universal calibrated value. Before printing, confirm a machine-specific limit above normal extrusion force and below the safe load of the mechanism and load cell. A previously verified value can be entered directly in `[filament_force]`.

If the machine can safely withstand cold-extrusion loads, the existing calibration command can be used outside a print job under local supervision. Confirm filament is loaded correctly, the nozzle is clear, and the entire extrusion move and possible load are safe. Defaults are illustrative; use manual configuration if safe cold extrusion cannot be confirmed.

```gcode
FILAMENT_FORCE_CAL_OH_SHIT APPLY=0
```

This turns off the hotend, waits for cooling and temporarily permits cold extrusion. Even `APPLY=0` physically moves the extruder. Defaults are `MAX_TEMP=50`, `EXTRUDE=8` mm, `SPEED=2` mm/s and `MARGIN=0.5`. The proposed threshold is the measured peak times MARGIN. The existing calibration algorithm only accepts a proposal when both the measured peak and the proposal exceed the current threshold. Otherwise it reports the measured peak and leaves the threshold unchanged. If a lower threshold is appropriate, calculate it from the reported peak and MARGIN, verify it against normal extrusion and safe load, and configure it manually. Enter the verified positive value as `oh_shit_force` in `filament_force.cfg`, save and restart; if the setting was previously saved in `printer.cfg` by `SAVE_CONFIG`, update the effective setting instead of defining it twice.

With `APPLY=1` (the command default), a valid proposal is applied and registered for `SAVE_CONFIG`; do not duplicate the saved setting in an include file. Do not repeat cold extrusion when a verified threshold is already available. After restarting, run `FILAMENT_FORCE_QUERY` to check the effective `oh_shit_force`. See the [configuration reference](docs/CONFIGURATION.md) for command parameters.

#### 3.2 Calibrate the hot unloaded reference (required)

**Complete this step before starting a job.** `sensor=load_cell_probe:ready` only confirms sensor availability. The example leaves `tare_reference_g` commented out. Without it the job stops at tare.

1. Verify the load cell is calibrated. Stabilize the hotend at printing temperature with a positive target. The heater must allow extrusion and the measured temperature must be within 10 °C of the target.
2. With the nozzle clear, extrusion load released and motion settled, run this command outside a print job.

```gcode
FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1
```

3. `CHECK=1` only reports a reading. For example, if the output contains `measured unloaded reference -23.450g (CHECK=1)`, uncomment the corresponding line under `[filament_force]` in the active `filament_force.cfg`. Use your own signed reading without units.

```ini
# Format example only. Replace with your measurement.
tare_reference_g: -23.450
```

4. Save the file and restart Klipper while idle. Recheck the reference after changes to mounting, calibration or printing conditions.

### 4. Capture a new tare in PRINT_START for every job

Preflight subscribes temporarily and drops the callback on the next batch after it ends. Run `FILAMENT_FORCE_TARE CONFIRM=1` after homing, meshing and lifting the nozzle, before positive extrusion. Only a successful tare starts continuous monitoring and stale-stream protection. `CHECK=1` only measures. Pause/resume preserves the tare. Completion, cancellation and print errors stop monitoring automatically.

Add `FILAMENT_FORCE_PREFLIGHT` before the first heater wait or move in `PRINT_START`. It requires new samples and aborts startup if none arrive. Keep the hot tare below. Kalico needs a total before current layer updates. Preflight reads the OrcaSlicer virtual SD header when available. For other formats, send `SET_PRINT_STATS_INFO TOTAL_LAYER=<actual count>` first.

The reference checks for residual load. Each job captures a fresh zero and keeps it in memory after validation. Insert these lines in your existing macro once the hotend is stable, the last contact probe is complete and the nozzle has moved clear, before the first positive E move including any purge line.

```gcode
M400
FILAMENT_FORCE_TARE CONFIRM=1
```

Look for `software tare locked` in the console. See [tare troubleshooting](docs/USER_GUIDE.md#tare-errors) if it fails.

### 5. Supervise a healthy print

#### Report layer numbers from OrcaSlicer

The basic profile does not learn. When enabled, learning starts at layer 2 by default and needs a reported layer number. In the active printer preset, add this line under **Machine G-code → Layer change G-code** (`layer_change_gcode`). Keep existing layer actions. Skip this step if a macro already reports each layer starting at 1.

```gcode
SET_PRINT_STATS_INFO CURRENT_LAYER={layer_num + 1}
```

A leading `;` comments out the command. Keep the existing `PRINT_START` call in the start G-code and let that macro tare once per job.

Save the preset and re-slice. When opening an older 3MF project, check that it uses the updated preset. In the exported G-code, verify that the first two layer changes contain `SET_PRINT_STATS_INFO CURRENT_LAYER=1` and `SET_PRINT_STATS_INFO CURRENT_LAYER=2` respectively, once per layer. Other slicers use their own layer variables.

#### Verify a test print

Upload a short, freshly sliced test file and start it. While supervising it, send `PAUSE` and confirm that the job pauses. Send `RESUME` and confirm that the printer returns to the saved position and continues.

During the test print, run `FILAMENT_FORCE_QUERY` again and check arming, speed-bin counts and model state. Use `FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0` to inspect detailed windows.

After resolving a plugin-owned fault, use `FILAMENT_FORCE_RESUME`. Use native `RESUME` for normal pauses. The [user guide](docs/USER_GUIDE.md) covers online Z correction, free-air diagnosis and toolchange integration.

---

<p align="center">
  <a href="LICENSE">License</a> · <a href="CHANGELOG.md">Version archive</a> · <a href="https://github.com/wangyh775/klipper-filament-force/issues">Issues</a>
</p>
