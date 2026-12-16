# Installation

[简体中文](INSTALL.zh-CN.md) | English · [Home](../README.md)

![Plugin link, example copy and include location](media/en/installation-paths.svg)

## Install the extra

Use the Klippy service account, a compatible Klipper/Kalico checkout and a calibrated `[load_cell_probe]` or `[load_cell]`. Finish the current print before installing.

The active printer configuration needs `[virtual_sdcard]` for file printing and `[pause_resume]` for the default fault pause and resume actions. Check existing includes before adding either section.

```sh
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
# Alternate printer configuration directory:
./install.sh ~/klipper --config-dir ~/printer_2_data/config
```

Pass `~/kalico` for a Kalico checkout. Each install overwrites four CFG files in `~/printer_data/config` or the path selected with `--config-dir`. Changed originals are backed up as `.bak` files under `.filament-force-backup-*/` in that directory. Restore sensor settings, tare reference, model switches and other machine values before restarting.

The required base file disables learning, statistical jam detection, runout and persistence by default. Uncomment either or both optional includes for online Z adjustment and manual free-air diagnosis. Automatic resume is off. The installer leaves `printer.cfg` untouched. Remove old profile includes and avoid wildcards that enable optional sections.

```ini
[include filament_force.cfg]
# [include filament_force_z_adjust.cfg]
# [include filament_force_diagnostic.cfg]
# [include filament_force_recording.cfg]
```

For research capture, also set `enabled: True` in the fourth file. See [recording and integrity checks](RECORDING.md).

## Verify that the extra loaded

Restart Klipper at idle and run `FILAMENT_FORCE_QUERY`. Check that the command responds and the sensor is ready, then follow the [user guide](USER_GUIDE.md) for tare and the first print.

**Required before printing** — Once the sensor is ready, follow [Quick start steps 3 and 4](../README.md#quick-start). Verify the machine-specific absolute force threshold `oh_shit_force`, measure the hot unloaded reference, enter the signed reading in `tare_reference_g`, save and restart, then add per-job tare to `PRINT_START`.

## Optional Moonraker notifications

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

See the [event protocol](EVENTS.md) for subscription and delivery behavior.
