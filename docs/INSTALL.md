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

Pass the actual Klippy checkout, such as `~/kalico`, if it differs. The installer links the extra, removes the legacy shim and stale bytecode, and automatically copies `filament_force.cfg` to `~/printer_data/config` or the directory selected by `--config-dir`. This works without a TTY. An existing destination is preserved.

The installer copies basic `filament_force.cfg` with absolute and sensor protection. Learning, statistical jam detection, runout trips and persistence are off. Choose just one profile. `filament_force_advanced.cfg` adds learning, statistical jam and runout detection, persistence and manual diagnosis. `filament_force_full.cfg` also enables online Z correction, automatic diagnosis and resume. Preserve calibration when switching. Review the qualification instructions in [configuration](CONFIGURATION.md) and set machine-specific values before including it. For base monitoring, omit the Z and diagnostic sections. When the configuration is ready, add the following to the active `printer.cfg` and restart while idle.

```ini
[include filament_force.cfg]
```

## Verify that the extra loaded

Restart Klipper at idle and run `FILAMENT_FORCE_QUERY`. Check that the command responds and the sensor is ready, then follow the [user guide](USER_GUIDE.md) for tare and the first print.

**Required before printing** — Once the sensor is ready, follow [Quick start steps 3 and 4](../README.md#quick-start). Measure the hot unloaded reference, enter the signed reading in `tare_reference_g`, save and restart, then add per-job tare to `PRINT_START`.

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
