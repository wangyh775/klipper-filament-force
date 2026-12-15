import configparser
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import Mock

import pytest

from filament_force.filament_force import load_config

if TYPE_CHECKING:
    from klippy.configfile import ConfigWrapper


class Config:
    def __init__(self, sections: dict[str, dict[str, Any]], name: str = "filament_force",
                 printer: Any = None, accessed: Any = None):
        self.sections = sections
        self.name = name
        self.printer = printer if printer is not None else Mock()
        self.accessed = accessed if accessed is not None else {}

    def get_name(self):
        return self.name

    def get_printer(self):
        return self.printer

    def get_prefix_options(self, prefix):
        return [key for key in self.sections.get(self.name, {}) if key.startswith(prefix)]

    def get_prefix_sections(self, prefix):
        return [self.getsection(name) for name in self.sections if name.startswith(prefix)]

    def has_section(self, name):
        return name in self.sections

    def getsection(self, name):
        return Config(self.sections, name, self.printer, self.accessed)

    def get(self, key, default=None, *, convert=None, **kwargs):
        value = self.sections.get(self.name, {}).get(key, default)
        if isinstance(value, str) and convert is not None:
            value = convert(value)
        if value is not None:
            self.accessed.setdefault(self.name, {})[key] = value
        return value

    def getfloat(self, key, default=None, **kwargs):
        return self.get(key, default, convert=float, **kwargs)

    def getint(self, key, default=None, **kwargs):
        return self.get(key, default, convert=int, **kwargs)

    def getboolean(self, key, default=None, **kwargs):
        return self.get(key, default, convert=lambda value: value.lower() == "true", **kwargs)

    def getfloatlist(self, key, default=None, **kwargs):
        return self.get(key, default, convert=lambda value: tuple(map(float, value.split(","))),
                        **kwargs)

    def getchoice(self, key, choices, default):
        return self.get(key, default)

    def error(self, message):
        return ValueError(message)


@pytest.fixture
def base(tmp_path: Path) -> dict[str, dict[str, Any]]:
    return {"filament_force": {"model_persistence": False,
                               "z_ownership_file": str(tmp_path / "z.json")}}


@pytest.mark.parametrize("z_enabled,diagnostic_enabled", [(False, False), (True, False),
                                                         (False, True), (True, True)])
def test_optional_sections_enable_their_own_stage(base, z_enabled, diagnostic_enabled):
    if z_enabled:
        base["filament_force_z_adjust"] = {"z_adjust_statistical_strategy": "fixed"}
    if diagnostic_enabled:
        base["filament_force_diagnostic"] = {"extrusion_distance": 24.0}
    cfg = Config(base)
    monitor = load_config(cast("ConfigWrapper", cfg))
    assert monitor.first_layer.enabled is z_enabled
    assert monitor.diagnostic_enabled is diagnostic_enabled
    assert monitor.diagnostic_auto is False
    assert monitor.auto_resume_enabled is False
    assert monitor.first_layer.max_height_mm is None
    json.dumps(cfg.accessed, allow_nan=False)


def test_old_diagnostic_switch_cannot_silently_enable_a_stage(base):
    base["filament_force_diagnostic"] = {"enabled": False, "extrusion_distance": 24.0}
    with pytest.raises(ValueError, match=r"enabled.*remove the section"):
        load_config(cast("ConfigWrapper", Config(base)))


def test_misplaced_options_name_the_destination(base):
    base["filament_force"]["first_layer_z_step"] = 0.03
    with pytest.raises(ValueError, match=r"first_layer_z_step.*\[filament_force_z_adjust\]"):
        load_config(cast("ConfigWrapper", Config(base)))


def test_migration_rejects_old_sections(base):
    base["filament_force_strategy absolute_force"] = {"force_limit": 3500.0}
    with pytest.raises(ValueError, match=r"absolute_force.*\[filament_force\]"):
        load_config(cast("ConfigWrapper", Config(base)))


def test_diagnostic_section_requires_positive_extrusion_distance(base):
    base["filament_force_diagnostic"] = {}
    with pytest.raises(ValueError, match="extrusion_distance"):
        load_config(cast("ConfigWrapper", Config(base)))


@pytest.mark.parametrize("distance,timeout,message", [
    (1.0, 60.0, "distance insufficient"),
    (24.0, 8.0, "timeout shorter than nominal move budget"),
])
def test_diagnostic_section_rejects_an_impossible_move(base, distance, timeout, message):
    base["filament_force_diagnostic"] = {"extrusion_distance": distance, "timeout": timeout}
    with pytest.raises(ValueError, match=message):
        load_config(cast("ConfigWrapper", Config(base)))


def test_diagnostic_startup_uses_fastest_possible_speed_with_matching(base):
    base["filament_force_diagnostic"] = {"extrusion_distance": 24.0, "timeout": 15.0,
                                        "speed": 3.0, "match_speed": True}
    monitor = load_config(cast("ConfigWrapper", Config(base)))
    assert monitor.diagnostic_enabled and monitor.diagnostic_match_speed


def test_force_error_correction_requires_a_finite_measured_slope(base):
    base["filament_force_z_adjust"] = {"z_adjust_force_slope_g_per_mm": float("inf")}
    with pytest.raises(ValueError, match="z_adjust_force_slope_g_per_mm"):
        load_config(cast("ConfigWrapper", Config(base)))


def test_resume_policy_cannot_allow_resume_in_z_correction_layers(base):
    base["filament_force_z_adjust"] = {"z_adjust_statistical_strategy": "fixed",
                                      "z_adjust_first_layers": 3}
    base["filament_force_diagnostic"] = {"extrusion_distance": 24.0,
                                        "auto_resume_enabled": True}
    with pytest.raises(ValueError, match="manual_recovery_layers"):
        load_config(cast("ConfigWrapper", Config(base)))


@pytest.mark.parametrize("suffix", ["", "_advanced"])
def test_supervised_profiles(base, suffix):
    example = configparser.ConfigParser(interpolation=None)
    example.read(Path(__file__).resolve().parents[1] / f"filament_force{suffix}.cfg",
                 encoding="utf-8")
    sections = {name: dict(example[name]) for name in example.sections()}
    options = sections["filament_force"]
    advanced = bool(suffix)
    assert example.getboolean("filament_force", "model_persistence") == advanced
    options.update(base["filament_force"])
    monitor = load_config(cast("ConfigWrapper", Config(sections)))
    assert monitor.model_learning == monitor.runout_detection == monitor.sigma_jam == advanced
    assert monitor.learn_from_layer == 2
    assert monitor.history_n == 32 and monitor.min_learn_windows == 12
    assert not monitor.first_layer.enabled
    assert monitor.diagnostic_enabled == advanced
    assert not monitor.diagnostic_auto and not monitor.auto_resume_enabled


def test_example_loads_all_stages_and_keeps_actions_separate(base):
    example = configparser.ConfigParser(interpolation=None)
    example.read(Path(__file__).resolve().parents[1] / "filament_force_full.cfg", encoding="utf-8")
    assert example.has_section("filament_force_z_adjust")
    assert "enabled" not in example["filament_force_diagnostic"]
    assert example.getboolean("filament_force_diagnostic", "auto")
    assert example.getboolean("filament_force_diagnostic", "auto_resume_enabled")
    assert example.getfloat("filament_force_diagnostic", "extrusion_distance") > 0
    assert example.get("filament_force_gcode", "resume_gcode").strip()
    sections = {name: dict(example[name]) for name in example.sections()}
    sections["filament_force"].update(base["filament_force"])
    config = Config(sections)
    monitor = load_config(cast("ConfigWrapper", config))
    assert monitor.model_learning and monitor.sigma_jam and monitor.runout_detection
    assert monitor.first_layer.enabled
    assert monitor.diagnostic_enabled and monitor.diagnostic_auto
    assert monitor.auto_resume_enabled
    for name, options in sections.items():
        if name.startswith("filament_force"):
            assert options.keys() <= config.accessed[name].keys()
    json.dumps(config.accessed, allow_nan=False)
