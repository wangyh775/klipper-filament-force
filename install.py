#!/usr/bin/env python3
"""
# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

# Package directory -> klippy/extras/filament_force
PACKAGE_NAME = "filament_force"
# Previous tool_state install used a file shim at extras/filament_force.py
LEGACY_SHIM = "filament_force.py"
CONFIG_FILES = (
    "filament_force.cfg",
    "filament_force_z_adjust.cfg",
    "filament_force_diagnostic.cfg",
    "filament_force_recording.cfg",
)
PRINTER_CONFIG_DIR = Path.home() / "printer_data" / "config"


def ensure_git_exclude(klipper_dir: Path, exclude_line: str) -> None:
    git_dir = klipper_dir / ".git"
    if not git_dir.is_dir():
        return
    exclude_file = git_dir / "info" / "exclude"
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    exclude_file.touch(exist_ok=True)
    lines = exclude_file.read_text().splitlines()
    if exclude_line not in lines:
        with exclude_file.open("a", encoding="utf-8") as fh:
            if lines and lines[-1]:
                fh.write("\n")
            fh.write(f"{exclude_line}\n")


def install_symlink(target: Path, link: Path) -> Path:
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        print(f"Refusing to replace non-symlink: {link}", file=sys.stderr)
        sys.exit(1)
    link.symlink_to(target)
    return link


def clear_stale_pyc(*roots: Path) -> list[Path]:
    """Remove __pycache__ trees and loose .pyc/.pyo under the given roots.

    Klipper may keep importing stale bytecode after source edits when the
    extras are symlinked in; wipe caches on every install.
    """
    removed: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        if not root.exists():
            continue
        resolved = root.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)

        for pycache in sorted(resolved.rglob("__pycache__"), reverse=True):
            if not pycache.is_dir():
                continue
            shutil.rmtree(pycache)
            removed.append(pycache)

        for pattern in ("*.pyc", "*.pyo"):
            for stale in resolved.rglob(pattern):
                if stale.is_file():
                    stale.unlink()
                    removed.append(stale)
    return removed


def remove_legacy_shim(extras_dir: Path) -> Path | None:
    """Drop extras/filament_force.py so the package directory can own the name."""
    shim = extras_dir / LEGACY_SHIM
    if not shim.exists() and not shim.is_symlink():
        return None
    if shim.is_symlink() or shim.is_file():
        shim.unlink()
        return shim
    print(f"Refusing to replace non-file: {shim}", file=sys.stderr)
    sys.exit(1)


def install(klipper_dir: Path, repo_dir: Path) -> None:
    if not klipper_dir.is_dir():
        print(f"Klipper directory does not exist: {klipper_dir}", file=sys.stderr)
        sys.exit(1)

    package_src = repo_dir / "src" / PACKAGE_NAME
    extras_dir = klipper_dir / "klippy" / "extras"
    package_link = extras_dir / PACKAGE_NAME

    if not package_src.is_dir():
        print(f"Package source not found: {package_src}", file=sys.stderr)
        sys.exit(1)

    extras_dir.mkdir(parents=True, exist_ok=True)
    removed_shim = remove_legacy_shim(extras_dir)

    install_symlink(package_src, package_link)
    ensure_git_exclude(klipper_dir, f"klippy/extras/{PACKAGE_NAME}")
    ensure_git_exclude(klipper_dir, f"klippy/extras/{LEGACY_SHIM}")

    cleared = clear_stale_pyc(package_src, package_link)
    extras_pycache = extras_dir / "__pycache__"
    if extras_pycache.is_dir():
        for pattern in ("filament_force*.pyc", "filament_force*.pyo"):
            for stale in extras_pycache.glob(pattern):
                stale.unlink()
                cleared.append(stale)

    print("Installed extras:")
    print(f"  {package_link} -> {package_src}")
    if removed_shim is not None:
        print(f"  removed legacy shim {removed_shim}")
    if cleared:
        print(f"Cleared {len(cleared)} stale bytecode path(s)")
    else:
        print("No stale bytecode to clear")
    print()


def install_configs(repo_dir: Path, config_dir: Path) -> None:
    """Stage the complete set, back up changed originals, then replace each file."""
    config_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".filament-force-", dir=config_dir) as directory:
        stage = Path(directory)
        originals: dict[Path, bytes | None] = {}
        for name in CONFIG_FILES:
            dest = config_dir / name
            if dest.is_symlink() or (dest.exists() and not dest.is_file()):
                raise ValueError(f"Expected a regular configuration file: {dest}")
            contents = (repo_dir / name).read_bytes()
            previous = dest.read_bytes() if dest.exists() else None
            if previous == contents:
                continue
            originals[dest] = previous
            (stage / name).write_bytes(contents)
            if previous is not None:
                shutil.copymode(dest, stage / name)

        if any(data is not None for data in originals.values()):
            backup = Path(mkdtemp(prefix=".filament-force-backup-", dir=config_dir))
            print(f"Backing up previous settings in {backup}")
            for dest, data in originals.items():
                if data is not None:
                    (backup / (dest.name + ".bak")).write_bytes(data)

        for dest, previous in originals.items():
            if dest.is_symlink() or (dest.read_bytes() if dest.exists() else None) != previous:
                raise RuntimeError(f"Configuration changed during install: {dest}")
        for dest in originals:
            (stage / dest.name).replace(dest)
            print(f"Installed {dest}")


def prompt_restart_klipper() -> None:
    if not sys.stdin.isatty():
        return
    answer = input("Restart klipper? (y/n) ").strip().lower()
    if answer in ("y", "yes"):
        subprocess.run(
            ["sudo", "systemctl", "restart", "klipper"],
            check=True,
        )


def install_moonraker(moonraker_dir: Path, repo_dir: Path) -> Path:
    components = moonraker_dir / "moonraker" / "components"
    if not components.is_dir() or not (components / "klippy_apis.py").is_file():
        raise ValueError(f"Not a Moonraker checkout: {moonraker_dir}")
    source = repo_dir / "src" / "filament_force_events.py"
    if not source.is_file():
        raise ValueError(f"Component source missing: {source}")
    link = components / "filament_force_events.py"
    if link.is_symlink() and link.resolve() != source.resolve():
        raise ValueError(f"Refusing to replace unrelated symlink: {link}")
    if link.exists() and not link.is_symlink():
        raise ValueError(f"Refusing to replace existing component: {link}")
    if not link.is_symlink():
        link.symlink_to(source.resolve())
    ensure_git_exclude(moonraker_dir, "moonraker/components/filament_force_events.py")
    stale = components / "__pycache__"
    if stale.is_dir():
        for path in stale.glob("filament_force_events.*.pyc"):
            path.unlink()
    return link


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Install filament_force into a Klipper extras directory."
    )
    parser.add_argument(
        "klipper_dir",
        nargs="?",
        default=os.path.expanduser("~/klipper"),
        help="Klipper checkout (default: ~/klipper)",
    )
    parser.add_argument("--moonraker-dir", type=Path, default=None,
                        help="Optionally install the event component into this Moonraker checkout")
    parser.add_argument("--config-dir", type=Path, default=PRINTER_CONFIG_DIR,
                        help="Overwrite four CFGs here with backups (default: ~/printer_data/config)")
    args = parser.parse_args()

    repo_dir = Path(__file__).resolve().parent
    klipper_dir = Path(args.klipper_dir).expanduser().resolve()

    install(klipper_dir, repo_dir)
    if args.moonraker_dir is not None:
        try:
            link = install_moonraker(args.moonraker_dir.expanduser().resolve(), repo_dir)
        except ValueError as exc:
            parser.error(str(exc))
        print(f"Moonraker component: {link}")
        print("Add [filament_force_events] to moonraker.conf, then restart Moonraker.")
    install_configs(repo_dir, args.config_dir.expanduser())
    print("Restore machine-specific settings from backup before restarting Klipper.")
    print("Include the base file in printer.cfg. Uncomment optional stages as needed.")
    for name in CONFIG_FILES:
        prefix = "" if name == CONFIG_FILES[0] else "# "
        print(f"  {prefix}[include {name}]")
    print()
    print("Set the measured tare reference and qualify the enabled stages before printing.")
    print()
    prompt_restart_klipper()


if __name__ == "__main__":
    main()
