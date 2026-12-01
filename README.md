<p align="center"><img src="docs/media/logo.svg" width="108" alt="filament_force"></p>

# filament_force

[简体中文](README.zh-CN.md) | English

A Klipper/Kalico extrusion-force monitor using a hotend load cell. It detects absolute-force overload, statistical high load and low-force runout, with optional early-layer online Z correction, paused free-air diagnosis and bounded recovery.

## Quick start

1. Use compatible Klippy/Kalico and a calibrated load cell, then follow [install and upgrade](docs/INSTALL.md).
2. Start with the base section in the [configuration reference](docs/CONFIGURATION.md), select the actual sensor and configure hot tare.
3. Follow the [user guide](docs/USER_GUIDE.md) to qualify healthy print evidence before enabling optional stages.

## Documentation

### Principles

- [System architecture](docs/ARCHITECTURE.md)
- [Base detection and first jam](docs/JAM_DETECTION.md)
- [Early-layer online Z correction](docs/Z_ADJUSTMENT.md)
- [Free-air diagnosis](docs/DIAGNOSTIC.md)

### Use and integration

- [Install and upgrade](docs/INSTALL.md)
- [Configuration reference](docs/CONFIGURATION.md)
- [User guide](docs/USER_GUIDE.md)
- [Event protocol](docs/EVENTS.md)

License · [GPL-3.0-or-later](LICENSE)
