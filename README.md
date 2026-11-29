<p align="center">
  <img src="docs/media/logo.svg" width="180" alt="filament_force">
</p>

# filament_force

[简体中文](README.zh-CN.md) | English

A load-cell-based extrusion fault detection, diagnosis and bounded recovery framework for Klipper/Kalico. Runs in Klippy, with optional Moonraker forwarding; no MCU rebuild or external Monitor dependency.

![System overview](docs/media/en/01-system.svg)

## Features

- First-stage jam detection: independent absolute force + dwell, and adaptive statistical HIGH using speed-bin models.
- Separate global LOW detection and on-demand filament presence check.
- Rolling force model, profile-specific persistence and restored-model validation.
- Optional free-air diagnosis, independent fault pause/resume hooks, bounded recovery and first-layer Z transactions.
- Independent monitoring-health watchdog and native events carrying bounded force traces.

![Window roles](docs/media/jam-windows.svg)

## Documentation

| Category | Reference |
|---|---|
| Installation and operation | [Installation and upgrades](docs/INSTALL.md) · [Configuration reference](docs/CONFIGURATION.md) · [Operations and commands](docs/USER_GUIDE.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) |
| System design | [Architecture and module ownership](docs/ARCHITECTURE.md) · [Event protocol and integration](docs/EVENTS.md) |
| Algorithms and safety | [Extrusion-force model and learning](docs/FORCE_MODEL.md) · [First-stage jam detection](docs/JAM_DETECTION.md) · [Runout and feed-loss detection](docs/RUNOUT_DETECTION.md) · [Free-air diagnosis](docs/DIAGNOSTIC.md) · [Fault pause, recovery and first-layer Z](docs/RECOVERY.md) · [Independent protection](docs/PROTECTION.md) |
| Validation | [Regression and hardware acceptance](docs/TESTING.md) |

## Quick start

Requires a compatible Klipper/Kalico checkout and calibrated [load_cell_probe] or [load_cell]. Stop printing before installation; back up existing CFG, model and Z ledger. See [installation](docs/INSTALL.md) for firmware paths, updates and rollback.

```sh
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
```

Include the sample config if not already included; merge only needed options, do not overwrite the machine CFG.

```ini
[include filament_force.cfg]
```

```gcode
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
```

Start with supervised healthy printing and verify force limits, baseline and learned references. Automatic diagnosis, automatic recovery and first-layer compensation default to disabled. Do not enable until separately qualified on hardware. Resolve module-owned faults using FILAMENT_FORCE_RESUME; ordinary pauses use native RESUME.

## Validation and safety

The integrated v0.2 runtime passed 218 automated tests (14 differential scenarios). Synthetic/mocked tests do not establish actual load-cell, heater, servo or Z-motion safety. Host-side protection is not a hardware interlock. All charts are schematic unless stated otherwise.

[Example configuration](filament_force.cfg) · [Changelog](CHANGELOG.md) · [Vector figure sources](docs/media/README.md)
