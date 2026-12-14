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
├── filament_force.cfg            # Klipper example configuration and hooks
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

Use `~/kalico` if that is the firmware checkout. The installer copies the example to `~/printer_data/config/filament_force.cfg` when the destination is absent. Use `--config-dir` for a different path.

### 2. Load base monitoring

For a fresh setup, replace the copied full-feature example with the base section below. Merge with existing machine settings if present, with one definition of this section. Use the name of your calibrated force sensor.

```ini
# filament_force.cfg
[filament_force]
sensor: load_cell_probe
extruder: extruder
continuous_detection: True
# tare_reference_g: <signed force measured below>
```

Add the include to the active `printer.cfg`:

```ini
[include filament_force.cfg]
```

Restart Klipper while idle and run `FILAMENT_FORCE_QUERY`. Check sensor readiness. The idle printer may show `armed=no`.

### 3. Measure the tare and wire print start

At stable printing temperature with the nozzle safely clear, the extrusion load released and motion settled, run:

```gcode
FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1
```

Enter the **signed** result as `tare_reference_g`, save and restart. In your existing `PRINT_START`, insert the following after the final contact probe and move to verified clearance, before the first positive E move:

```gcode
M400
FILAMENT_FORCE_TARE CONFIRM=1
```

### 4. Supervise a healthy print

#### Report layer numbers from OrcaSlicer

Learning starts at layer 2 by default and needs a reported layer number. In the active printer preset, add this line under **Machine G-code → Layer change G-code** (`layer_change_gcode`). Keep existing layer actions. Skip this step if a macro already reports each layer starting at 1.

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
