from types import SimpleNamespace
from typing import Any

import pytest

from filament_force.section_config import SectionConfig, diagnostic_overrides, validate_shared_diagnostic


class Config:
    def __init__(self, sections: dict[str, dict[str, Any]], name: str = "filament_force"):
        self.sections = sections
        self.name = name

    def get_name(self):
        return self.name

    def get_prefix_options(self, prefix):
        return [k for k in self.sections[self.name] if k.startswith(prefix)]

    def has_section(self, name):
        return name in self.sections

    def getsection(self, name):
        return Config(self.sections, name)

    def getfloat(self, key, default=None, **kwargs):
        return self.sections[self.name].get(key, default)

    getint = getfloat
    getboolean = getfloat

    def error(self, message):
        return ValueError(message)


def test_legacy_and_sections_resolve_identical_effective_settings():
    legacy = SectionConfig(Config({"filament_force": {"diagnostic_speed": 2., "oh_shit_force": 3500.}}))
    scoped = SectionConfig(Config({"filament_force": {},
        "filament_force_diagnostic": {"speed": 2., "extrusion_distance": 24.},
        "filament_force_strategy absolute_force": {"force_limit": 3500.}}))
    assert legacy.getfloat("diagnostic_speed", 3.) == scoped.getfloat("diagnostic_speed", 3.)
    assert legacy.getfloat("oh_shit_force", 4000.) == scoped.getfloat("oh_shit_force", 4000.)
    assert scoped.getfloat("diagnostic_max_extrusion", 0.) == 24.
    assert scoped.location("oh_shit_force") == ("filament_force_strategy absolute_force", "force_limit")
    assert legacy.location("oh_shit_force") == ("filament_force", "oh_shit_force")


def test_duplicate_legacy_and_scoped_option_rejected():
    with pytest.raises(ValueError, match="duplicate option diagnostic_speed"):
        SectionConfig(Config({"filament_force": {"diagnostic_speed": 2.},
                              "filament_force_diagnostic": {"speed": 3.}}))


def test_diagnosis_requires_primary_detector_settings():
    cfg = Config({"filament_force": {},
        "filament_force_diagnostic_strategy statistical_force": {"confirm_windows": 2},
        "filament_force_diagnostic_strategy absolute_force": {"dwell_s": .1}})
    overrides, dwell = diagnostic_overrides(cfg)
    host = SimpleNamespace(high_sigma=4., min_delta_g=15., confirm_windows=3,
        recover_windows=2, drop_ratio=.35, runout_max_level_g=80., sigma_jam=True,
        confirm_max_gap_s=30., oh_shit_force=4000., jam_dwell_s=.15, diagnostic_limit=0.)
    validate_shared_diagnostic(host, cfg, {"confirm_windows": 3}, .15)
    with pytest.raises(ValueError, match="share thresholds and confirmation"):
        validate_shared_diagnostic(host, cfg, overrides, .15)
    with pytest.raises(ValueError, match="share thresholds and confirmation"):
        validate_shared_diagnostic(host, cfg, {}, dwell)
    host.diagnostic_limit = 3500.
    with pytest.raises(ValueError, match="share thresholds and confirmation"):
        validate_shared_diagnostic(host, cfg, {}, None)
