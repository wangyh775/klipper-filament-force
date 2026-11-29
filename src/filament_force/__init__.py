"""
# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.
"""

# filament_force Klippy extra package.
#
# Symlink this directory to <klipper>/klippy/extras/filament_force so
# [filament_force] resolves via load_config.

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .filament_force import FilamentForce as FilamentForce, load_config as load_config

__all__ = ["FilamentForce", "load_config"]


def __getattr__(name: str) -> Any:
    """Load the Klippy adapter only when its public entrypoints are requested."""
    if name in __all__:
        from .filament_force import FilamentForce, load_config
        globals().update(FilamentForce=FilamentForce, load_config=load_config)
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
