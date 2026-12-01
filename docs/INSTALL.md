# Install and upgrade

[简体中文](INSTALL.zh-CN.md) | English · [Home](../README.md)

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

Back up the active CFG, force model and Z ledger. Follow the [migration map](CONFIGURATION.md#migrating-older-cfgs), then pull with `git pull --ff-only`, run the installer again, and restart only after the active CFG has been migrated. Keep formerly disabled stages absent. A Git pull alone leaves the existing printer CFG intact. Use a manual upgrade for this layout change so that you can migrate the file before a service restart.

Run `FILAMENT_FORCE_QUERY` after restarting. To roll back while idle, check out the known working commit, rerun the installer, then restore the matching CFG and model backup before restarting. Preserve the Z ledger for reconciliation.

For optional Moonraker event forwarding, follow the [event interface guide](EVENTS.md).
