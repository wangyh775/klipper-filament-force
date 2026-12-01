# Install and upgrade

[简体中文](INSTALL.zh-CN.md) | English · [Home](../README.md)

![Plugin link, example copy and include location](media/en/installation-paths.svg)

## Install

Use the Klippy service account, a compatible Klipper/Kalico checkout and a calibrated `[load_cell_probe]` or `[load_cell]`. Finish the current print before installing.

```sh
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
# Alternate printer configuration directory:
./install.sh ~/klipper --config-dir ~/printer_2_data/config
```

Pass the actual Klippy checkout, such as `~/kalico`, if it differs. The installer links the extra, removes the legacy shim and stale bytecode, and automatically copies `filament_force.cfg` to `~/printer_data/config` or the directory selected by `--config-dir`. This works without a TTY. An existing destination is preserved.

The copied file is a full-feature example with online Z correction, automatic free-air diagnosis and automatic resume enabled. Review the qualification instructions in [configuration](CONFIGURATION.md) and set machine-specific values before including it. For base monitoring, omit the Z and diagnostic sections. When the configuration is ready, add the following to the active `printer.cfg` and restart while idle.

```ini
[include filament_force.cfg]
```

## Upgrade and rollback

Back up the active CFG, force model and Z ledger. Follow the [migration map](#migrating-older-cfgs), then pull with `git pull --ff-only`, run the installer again, and restart only after the active CFG has been migrated. Keep formerly disabled stages absent. A Git pull alone leaves the existing printer CFG intact. Use a manual upgrade for this layout change so that you can migrate the file before a service restart.

Run `FILAMENT_FORCE_QUERY` after restarting. To roll back while idle, check out the known working commit, rerun the installer, then restore the matching CFG and model backup before restarting. Preserve the Z ledger for reconciliation.


### Migrating older CFGs

Back up the active CFG, force model and Z ledger before upgrading. Keep each option in its new section. Previous section aliases and the flat forms of moved options produce a migration error at startup.

- Move old signal, absolute/statistical strategy and speed-bin model values to `[filament_force]`. Rename `force_limit` to `oh_shit_force`, `dwell_s` to `jam_dwell_s`, and `persistence`, `file`, `profile`, `save_interval` to their `model_` names. Keep a `SAVE_CONFIG` force limit in `printer.cfg` without duplicating it in the include.
- If `first_layer_z_enabled` was true, move the Z settings to `[filament_force_z_adjust]` and remove the old switch. If it was false or absent, omit that section. Keep the existing `z_ownership_file` path in the base section even when Z correction is disabled.
- If old `diagnostic_enabled` or `enabled` was true, retain `[filament_force_diagnostic]` and remove the switch. Map flat `diagnostic_auto`, `diagnostic_match_speed`, `diagnostic_speed`, `diagnostic_max_extrusion`, `diagnostic_timeout` and `diagnostic_healthy_windows` to `auto`, `match_speed`, `speed`, `extrusion_distance`, `timeout` and `healthy_windows`. If diagnosis was disabled, omit the section. Move `auto_resume_*` and `recovery_verify_timeout` from the old recovery section into this section. Set `manual_recovery_layers` to the former `z_adjust_first_layers` used for early-layer recovery.
- Move the four `*_gcode` action templates to `[filament_force_gcode]`. Keep independently defined action macros.
- Drop `tare_mode`, `baseline_timeout_s`, `first_layer_z_max_force`, `first_layer_verify_windows`, `first_layer_min_improvement`, `diagnostic_force_limit`, `diagnostic_force_min`, `diagnostic_force_max`, `diagnostic_pulse_mm`, `diagnostic_pulses`, `diagnostic_baseline_span` and `diagnostic_max_pending_mm`. The online Z path verifies with the base detector. Second diagnosis uses the shared detector in place of the retired `filament_force_diagnostic_strategy` sections.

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
