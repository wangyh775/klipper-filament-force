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
    <td width="50%" valign="top"><p><img src="docs/media/icons/recovery.svg" width="26" height="26" alt=""> <strong><a href="docs/RECOVERY.md">Fault recovery</a></strong></p><p>Dedicated pause/resume, bounded retries and first-layer Z correction</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/protection.svg" width="26" height="26" alt=""> <strong><a href="docs/PROTECTION.md">Independent protection</a></strong></p><p>Sample health, watchdog and coordinate transaction guards</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/events.svg" width="26" height="26" alt=""> <strong><a href="docs/EVENTS.md">Native event interface</a></strong></p><p>Optional Moonraker forwarding and fault force traces</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/status.svg" width="26" height="26" alt=""> <strong><a href="docs/USER_GUIDE.md">Status and logs</a></strong></p><p>Model queries, learning logs and diagnostic status</p></td>
  </tr>
</table>

## System architecture

![01 System architecture — inputs, detection, fault handling and interfaces](docs/media/en/01-system.svg)

The hard-force and statistical detection paths converge on a shared fault lifecycle; event forwarding is observational and independent of local protection. See [system architecture](docs/ARCHITECTURE.md).

## Documentation

<table>
  <tr>
    <td width="50%" valign="top"><p><strong>Installation &amp; operation</strong></p><ul><li><a href="docs/INSTALL.md">Installation &amp; upgrades</a></li><li><a href="docs/CONFIGURATION.md">Configuration reference</a></li><li><a href="docs/USER_GUIDE.md">Operations &amp; commands</a></li><li><a href="docs/TROUBLESHOOTING.md">Troubleshooting</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>Detection algorithms</strong></p><ul><li><a href="docs/ALGORITHM.md"><strong>Complete algorithm</strong></a></li><li><a href="docs/FORCE_MODEL.md">Force model &amp; learning</a></li><li><a href="docs/JAM_DETECTION.md">First-stage jam detection</a></li><li><a href="docs/RUNOUT_DETECTION.md">Runout detection</a></li></ul></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><strong>Diagnosis &amp; recovery</strong></p><ul><li><a href="docs/DIAGNOSTIC.md">Free-air diagnosis</a></li><li><a href="docs/RECOVERY.md">Fault recovery &amp; first-layer Z</a></li><li><a href="docs/PROTECTION.md">Independent protection</a></li></ul></td>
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

Add the include to printer.cfg if absent. Merge only necessary settings from the [example CFG](filament_force.cfg); never overwrite the existing machine configuration.

```ini
[include filament_force.cfg]
```

**3. Check status**

```gcode
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
```

Commission with a supervised healthy print; verify calibration, baseline, safe force limits and learned references. Automatic diagnosis, recovery and first-layer Z correction default to off; enable only after hardware acceptance. Resolve module-owned faults before FILAMENT_FORCE_RESUME; ordinary pauses use native RESUME.

---

<p align="center">
  <a href="LICENSE">License</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="https://github.com/wangyh775/klipper-filament-force/issues">Issues</a> · <a href="docs/media/README.md">SVG sources</a>
</p>
