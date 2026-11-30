"""Route existing options to optional typed CFG sections without changing defaults."""
from __future__ import annotations

from typing import Any

from .strategies import StatisticalConfig

# (section suffix, legacy key -> scoped key)
GROUPS = {
    "signal": {k: k for k in (
        "tare_mode", "tare_duration", "tare_reference_g", "tare_reference_tolerance_g",
        "baseline_time", "baseline_max_span_g",
        "baseline_timeout_s", "rolling_window", "detection_length",
        "min_e_speed", "poll_interval_ms", "sample_max_age_s",
        "window_min_samples", "window_max_sample_gap_s", "sensor_timeout_s",
        "idle_reset_s", "min_learn_s")},
    "strategy absolute_force": {"oh_shit_force": "force_limit", "jam_dwell_s": "dwell_s"},
    "strategy statistical_force": {k: k for k in (
        "statistical_strategy", "high_sigma", "min_delta_g", "sigma_jam", "confirm_windows",
        "recover_windows", "confirm_max_gap_s", "drop_ratio", "runout_max_level_g")},
    "model speed_bin": {"speed_bins": "speed_bins", "history_n": "history_n",
        "min_learn_windows": "min_learn_windows", "learn_from_layer": "learn_from_layer",
        "model_persistence": "persistence",
        "model_file": "file", "model_profile": "profile", "model_save_interval": "save_interval"},
    "diagnostic": {"diagnostic_enabled": "enabled", "diagnostic_auto": "auto",
        "diagnostic_match_speed": "match_speed", "diagnostic_speed": "speed",
        "diagnostic_max_extrusion": "extrusion_distance", "diagnostic_timeout": "timeout",
        "diagnostic_healthy_windows": "healthy_windows"},
    "diagnostic_strategy absolute_force": {"diagnostic_force_limit": "force_limit"},
    "recovery": {k: k for k in (
        "auto_resume_enabled", "auto_resume_max_attempts", "auto_resume_job_max_attempts",
        "auto_resume_verify_windows", "auto_resume_reset_s", "recovery_verify_timeout",
        "first_layer_z_enabled", "first_layer_z_step", "first_layer_z_max_adjustments",
        "first_layer_z_cooldown_s", "first_layer_z_max_height", "first_layer_z_max_force",
        "first_layer_z_max_total", "first_layer_verify_windows", "first_layer_min_improvement",
        "z_ownership_file", "z_adjust_first_layers", "z_adjust_statistical_strategy",
        "z_adjust_force_slope_g_per_mm")},
}


class SectionConfig:
    """Use Klippy's original typed readers and access tracking for every option.

    An option may be specified in exactly one location. No silent precedence,
    and no new fingerprint fields for identical effective primary settings.
    """
    def __init__(self, base: Any):
        self.base = base
        self.routes: dict[str, tuple[Any, str]] = {}
        main_options = set(base.get_prefix_options(""))
        for suffix, mapping in GROUPS.items():
            name = "filament_force_" + suffix
            if not base.has_section(name):
                continue
            section = base.getsection(name)
            options = set(section.get_prefix_options(""))
            for legacy, scoped in mapping.items():
                if scoped not in options:
                    continue
                if legacy in main_options:
                    raise base.error(f"filament_force: duplicate option {legacy} / {name}.{scoped}")
                self.routes[legacy] = section, scoped

    def location(self, key: str) -> tuple[str, str]:
        section, option = self.routes.get(key, (self.base, key))
        return section.get_name(), option

    def __getattr__(self, name: str) -> Any:
        if name not in ("get", "getfloat", "getint", "getboolean", "getchoice", "getfloatlist"):
            return getattr(self.base, name)
        def read(key: str, *args: Any, **kwargs: Any) -> Any:
            section, option = self.routes.get(key, (self.base, key))
            return getattr(section, name)(option, *args, **kwargs)
        return read


def diagnostic_overrides(config: Any) -> tuple[dict[str, Any], float | None]:
    """Read legacy options so conflicting diagnosis settings can be reported."""
    result: dict[str, Any] = {}
    name = "filament_force_diagnostic_strategy statistical_force"
    if config.has_section(name):
        section = config.getsection(name)
        for key in ("high_sigma", "min_delta_g", "max_gap_s"):
            value = section.getfloat(key, None, above=0.0)
            if value is not None:
                result[key] = value
        for key in ("confirm_windows", "recover_windows"):
            value = section.getint(key, None, minval=1)
            if value is not None:
                result[key] = value
        value = section.getfloat("drop_ratio", None, minval=0.0, maxval=1.0)
        if value is not None:
            result["drop_ratio"] = value
        value = section.getfloat("runout_max_level_g", None, minval=0.0)
        if value is not None:
            result["runout_max_level_g"] = value
        value = section.getboolean("trip_high", None)
        if value is not None:
            result["trip_high"] = value
    dwell = None
    name = "filament_force_diagnostic_strategy absolute_force"
    if config.has_section(name):
        dwell = config.getsection(name).getfloat("dwell_s", None, above=0.0)
    return result, dwell


def primary_statistical(host: Any) -> StatisticalConfig:
    return StatisticalConfig(high_sigma=host.high_sigma, min_delta_g=host.min_delta_g,
        confirm_windows=host.confirm_windows, recover_windows=host.recover_windows,
        drop_ratio=host.drop_ratio, runout_max_level_g=host.runout_max_level_g,
        trip_high=host.sigma_jam, max_gap_s=host.confirm_max_gap_s)


def validate_shared_diagnostic(host: Any, config: Any,
                               overrides: dict[str, Any], dwell: float | None) -> None:
    primary = primary_statistical(host)
    if (host.diagnostic_limit not in (0, host.oh_shit_force)
            or dwell not in (None, host.jam_dwell_s)
            or any(getattr(primary, key) != value for key, value in overrides.items())):
        raise config.error(
            "filament_force: printing and floating detection share thresholds and confirmation; "
            "remove differing diagnostic strategy settings")
