"""Validate the staged Klippy configuration layout."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .strategies import StatisticalConfig

if TYPE_CHECKING:
    from klippy.configfile import ConfigWrapper

Z_ADJUST = "filament_force_z_adjust"
DIAGNOSTIC = "filament_force_diagnostic"
GCODE = "filament_force_gcode"

_Z_OPTIONS = frozenset({
    "z_adjust_first_layers", "first_layer_z_step", "first_layer_z_max_adjustments",
    "first_layer_z_cooldown_s", "first_layer_z_max_height", "first_layer_z_max_total",
    "z_adjust_statistical_strategy", "z_adjust_force_slope_g_per_mm",
})
_DIAGNOSTIC_OPTIONS = frozenset({
    "auto", "match_speed", "speed", "extrusion_distance", "timeout", "healthy_windows",
    "diagnostic_max_sample_gap_s", "diagnostic_shutdown_on_limit",
    "auto_resume_enabled", "auto_resume_max_attempts", "auto_resume_job_max_attempts",
    "auto_resume_verify_windows", "auto_resume_reset_s", "recovery_verify_timeout",
    "manual_recovery_layers",
})
_GCODE_OPTIONS = frozenset({"runout_gcode", "jam_gcode", "recover_gcode", "resume_gcode"})
_OPTION_SECTIONS = {
    key: section for section, keys in (
        (Z_ADJUST, _Z_OPTIONS), (DIAGNOSTIC, _DIAGNOSTIC_OPTIONS), (GCODE, _GCODE_OPTIONS)
    ) for key in keys
}
_OLD_DIAGNOSTIC_NAMES = {
    "diagnostic_auto": "auto", "diagnostic_match_speed": "match_speed",
    "diagnostic_speed": "speed", "diagnostic_max_extrusion": "extrusion_distance",
    "diagnostic_timeout": "timeout", "diagnostic_healthy_windows": "healthy_windows",
}
_RETIRED_OPTIONS = frozenset({
    "baseline_timeout_s", "tare_mode", "first_layer_z_max_force", "first_layer_verify_windows",
    "first_layer_min_improvement", "diagnostic_force_limit", "diagnostic_force_min",
    "diagnostic_force_max", "diagnostic_pulse_mm", "diagnostic_pulses",
    "diagnostic_baseline_span", "diagnostic_max_pending_mm",
})
_OLD_SECTIONS = {
    "filament_force_signal": "[filament_force]",
    "filament_force_strategy absolute_force": "[filament_force]",
    "filament_force_strategy statistical_force": "[filament_force]",
    "filament_force_model speed_bin": "[filament_force]",
    "filament_force_recovery": f"[{Z_ADJUST}] and [{DIAGNOSTIC}]",
    "filament_force_diagnostic_strategy absolute_force": "[filament_force]",
    "filament_force_diagnostic_strategy statistical_force": "[filament_force]",
}


class SectionConfig:
    def __init__(self, base: ConfigWrapper):
        for section in base.get_prefix_sections("filament_force_"):
            name = section.get_name()
            if name in _OLD_SECTIONS:
                raise base.error(f"filament_force: migrate [{name}] to {_OLD_SECTIONS[name]}; "
                                 "see docs/CONFIGURATION.md")
        self.z_enabled = base.has_section(Z_ADJUST)
        self.diagnostic_enabled = base.has_section(DIAGNOSTIC)
        self.z_adjust = base.getsection(Z_ADJUST)
        self.diagnostic = base.getsection(DIAGNOSTIC)
        self.gcode = base.getsection(GCODE)

        for section in (base, self.z_adjust, self.diagnostic, self.gcode):
            name = section.get_name()
            if not base.has_section(name):
                continue
            for key in section.get_prefix_options(""):
                self._check_option(base, name, key)

    @staticmethod
    def _check_option(base: ConfigWrapper, name: str, key: str) -> None:
        if (key in {"first_layer_z_enabled", "diagnostic_enabled"}
                or (name == DIAGNOSTIC and key == "enabled")):
            target = Z_ADJUST if key == "first_layer_z_enabled" else DIAGNOSTIC
            raise base.error(f"filament_force: {key} is retired; remove the section [{target}] "
                             "to keep it disabled, or add the section without this option to enable it")
        if key in _RETIRED_OPTIONS:
            raise base.error(f"filament_force: option {key} is retired; see docs/CONFIGURATION.md")
        if key in _OLD_DIAGNOSTIC_NAMES:
            raise base.error(f"filament_force: move {key} to [{DIAGNOSTIC}] as "
                             f"{_OLD_DIAGNOSTIC_NAMES[key]}")
        expected = _OPTION_SECTIONS.get(key, "filament_force")
        if name != expected:
            raise base.error(f"filament_force: option {key} belongs in [{expected}]")


def primary_statistical(host: Any) -> StatisticalConfig:
    return StatisticalConfig(high_sigma=host.high_sigma, min_delta_g=host.min_delta_g,
        confirm_windows=host.confirm_windows, recover_windows=host.recover_windows,
        drop_ratio=host.drop_ratio, runout_max_level_g=host.runout_max_level_g,
        trip_high=host.sigma_jam, trip_low=host.runout_detection,
        model_learning=host.model_learning, max_gap_s=host.confirm_max_gap_s)
