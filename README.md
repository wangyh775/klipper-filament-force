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
    <td width="50%" valign="top"><p><img src="docs/media/icons/model.svg" width="26" height="26" alt=""> <strong><a href="docs/FORCE_MODEL.md">Adaptive force model</a></strong></p><p>Speed bins, rolling learning and persistent profiles</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/jam.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.md">Dual jam detection</a></strong></p><p>Hard-force dwell and adaptive statistical HIGH</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/runout.svg" width="26" height="26" alt=""> <strong><a href="docs/RUNOUT_DETECTION.md">Runout detection</a></strong></p><p>Global LOW and on-demand filament presence check</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/diagnosis.svg" width="26" height="26" alt=""> <strong><a href="docs/DIAGNOSTIC.md">Free-air diagnosis</a></strong></p><p>Check whether excessive resistance persists off the print</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/recovery.svg" width="26" height="26" alt=""> <strong><a href="docs/RECOVERY.md">Fault recovery</a></strong></p><p>Dedicated pause/resume, bounded retries and early-layer online Z correction</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/protection.svg" width="26" height="26" alt=""> <strong><a href="docs/PROTECTION.md">Independent protection</a></strong></p><p>Sample health, watchdog and coordinate transaction guards</p></td>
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
    <td width="50%" valign="top"><p><strong>Installation &amp; operation</strong></p><ul><li><a href="docs/INSTALL.md">Installation &amp; upgrades</a></li><li><a href="docs/CONFIGURATION.md">Configuration reference</a></li><li><a href="docs/USER_GUIDE.md">Operations &amp; commands</a></li><li><a href="docs/TROUBLESHOOTING.md">Troubleshooting</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>Detection algorithms</strong></p><ul><li><a href="docs/FORCE_MODEL.md">Force model &amp; learning</a></li><li><a href="docs/JAM_DETECTION.md">First-stage jam detection</a></li><li><a href="docs/RUNOUT_DETECTION.md">Runout detection</a></li></ul></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><strong>Diagnosis &amp; recovery</strong></p><ul><li><a href="docs/DIAGNOSTIC.md">Free-air diagnosis</a></li><li><a href="docs/RECOVERY.md">Fault recovery &amp; early-layer online Z</a></li><li><a href="docs/PROTECTION.md">Independent protection</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>Development &amp; integration</strong></p><ul><li><a href="docs/ARCHITECTURE.md">System architecture</a></li><li><a href="docs/EVENTS.md">Event protocol &amp; integration</a></li><li><a href="docs/TESTING.md">Testing &amp; hardware acceptance</a></li></ul></td>
  </tr>
</table>

## Quick start

Requires compatible Klipper/Kalico and a calibrated `[load_cell_probe]` or `[load_cell]`. Stop printing and back up the machine configuration, model and Z ledger before installation.

**1. Install**

```bash
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
```

If the firmware checkout is elsewhere, change the path. See [installation and upgrades](docs/INSTALL.md).

**2. Configure**

The installer can offer to copy `filament_force.cfg` into `~/printer_data/config/` when run interactively. If you decline the prompt or installation is non-interactive, copy the example manually (change the path if your printer uses a different config directory):

```bash
mkdir -p ~/printer_data/config
cp -n ./filament_force.cfg ~/printer_data/config/filament_force.cfg
```

`cp -n` leaves an existing file untouched. Review the copied `filament_force.cfg`, especially the `sensor` object and any machine-specific settings. If you already have a `[filament_force]` section, merge the required options instead of creating a duplicate. Add this include to your actual `printer.cfg`:

```ini
[include filament_force.cfg]
```

At printing temperature with the nozzle safely clear and the extrusion load released, run `FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1` and set `tare_reference_g` to the signed reading. In `PRINT_START`, call `FILAMENT_FORCE_TARE CONFIRM=1` after the final contact probe and the move to free air, before any positive print E. Each job captures its own tare. See [hot tare setup](docs/CONFIGURATION.md#hot-tare).

The example file also contains two optional weak execution hooks. Leave either macro section absent/commented to use that action's native default. Define them only when you need to adapt the module-owned fault pause/resume to machine-specific macros:

```ini
[gcode_macro FILAMENT_FORCE_PAUSE_ACTION]
gcode:
    PAUSE

[gcode_macro FILAMENT_FORCE_RESUME_ACTION]
gcode:
    RESUME {("VELOCITY=" ~ params.VELOCITY) if "VELOCITY" in params else ""}
```

- `FILAMENT_FORCE_PAUSE_ACTION` is the low-level action called by the module when it requests a fault-owned pause. The example delegates to native `PAUSE`; the module checks that the printer actually became paused before acknowledging ownership. It receives `REASON` if your macro needs to branch or log by fault type.
- `FILAMENT_FORCE_RESUME_ACTION` is the low-level action called by the module's fault-recovery path. It receives `MODE`, `REASON`, and optional `VELOCITY`; the example forwards `VELOCITY` only when supplied and then invokes native `RESUME`.
- Keep `FILAMENT_FORCE_PAUSE` and `FILAMENT_FORCE_RESUME` as the module lifecycle entrypoints. Do not call either lifecycle command recursively from its own `*_ACTION` hook; in particular, `FILAMENT_FORCE_RESUME_ACTION` must call the underlying resume path, not `FILAMENT_FORCE_RESUME`.
- If `FILAMENT_FORCE_RESUME_ACTION` is not defined, the default resume action uses the configured `resume_gcode` template when present, otherwise native `RESUME`. Defining a custom `FILAMENT_FORCE_RESUME_ACTION` replaces that default, so `resume_gcode` is not automatically run; call your intended machine-specific resume macro explicitly if you still need it.

The two hooks are independent: you can customize pause, resume, both, or neither. Keep diagnosis, automatic recovery and early-layer online Z correction disabled until their machine-specific motion and safety conditions have been validated.

**3. Check status**

```gcode
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
```

Commission with a supervised healthy print; verify calibration, baseline, safe force limits and learned references. Automatic diagnosis, recovery and early-layer online Z correction default to off; enable only after hardware acceptance. Resolve module-owned faults before FILAMENT_FORCE_RESUME; ordinary pauses use native RESUME.

---

<p align="center">
  <a href="LICENSE">License</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="https://github.com/wangyh775/klipper-filament-force/issues">Issues</a> · <a href="docs/media/README.md">SVG sources</a>
</p>
