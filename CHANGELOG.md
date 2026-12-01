# 版本与旧配置归档 / Version and legacy CFG archive

项目处于初代开发阶段。用 Git 提交和 PR 追踪版本。运行中的配置格式以所在提交的 `filament_force.cfg` 和配置手册为准。

The project is in initial development. Git commits and PRs track versions. Use the example CFG and reference manual from the installed commit.

## Git 记录 / Git history

| 提交 / Commit | 变更 / Change |
|---|---|
| `3cf4149` | 统一连续浮空诊断与热态去皮。 Shared continuous free-air diagnosis and hot tare. |
| `7ab89c1` | 按流程分段，安装器自动复制示例。 Staged CFG and automatic example installation. |
| `d236316` | 归并双语文档和 SVG。 Consolidated bilingual documentation and SVG illustrations. |

## 旧配置迁移

按旧配置的实际启用状态迁移。旧开关为 `False` 或省略时，新 CFG 也省略对应可选段。每项参数只写在新版指定的段。启动时遇到旧段或错放参数，会提示应迁移的位置。

| 旧位置或参数 | 新写法 |
|---|---|
| `[filament_force_signal]`、`[filament_force_strategy statistical_force]` | 并入 `[filament_force]`，沿用原参数名。 |
| `[filament_force_strategy absolute_force]` | 并入基础段。将 `force_limit` 改为 `oh_shit_force`，`dwell_s` 改为 `jam_dwell_s`。通过 `SAVE_CONFIG` 保存的阈值留在 `printer.cfg`。 |
| `[filament_force_model speed_bin]` | 并入基础段。将 `persistence`、`file`、`profile`、`save_interval` 加上 `model_` 前缀，其余沿用原名。 |
| `first_layer_z_enabled` 和旧恢复段中的 Z 补偿参数 | 原先为真时将补偿参数移到 `[filament_force_z_adjust]`，由段标题启用。原 `z_ownership_file` 路径留在基础段。 |
| `diagnostic_enabled` 或旧诊断段的 `enabled` | 原先为真时保留 `[filament_force_diagnostic]`，删除旧开关。旧主段的 `diagnostic_auto`、`diagnostic_match_speed`、`diagnostic_speed`、`diagnostic_max_extrusion`、`diagnostic_timeout`、`diagnostic_healthy_windows` 对应新版的 `auto`、`match_speed`、`speed`、`extrusion_distance`、`timeout`、`healthy_windows`。 |
| 旧恢复段中的自动恢复参数 | 将 `auto_resume_*` 和 `recovery_verify_timeout` 放在诊断段末尾。将 `manual_recovery_layers` 设为旧版用于限制早期恢复的 `z_adjust_first_layers`，保留原来的人工恢复范围。 |
| `runout_gcode`、`jam_gcode`、`recover_gcode`、`resume_gcode` | 移到 `[filament_force_gcode]`。独立的 `[gcode_macro ...]` 仍各自保留。 |

删除旧去皮项 `tare_mode`、`baseline_timeout_s`，以及旧补偿验证项 `first_layer_z_max_force`、`first_layer_verify_windows`、`first_layer_min_improvement`。当前补偿复用基础检测验证。

删除旧诊断策略段及退役参数 `diagnostic_force_limit`、`diagnostic_force_min`、`diagnostic_force_max`、`diagnostic_pulse_mm`、`diagnostic_pulses`、`diagnostic_baseline_span`、`diagnostic_max_pending_mm`。二次浮空诊断沿用基础检测的阈值与确认规则。

## Migrating older CFGs

Back up the active CFG, force model and Z ledger before upgrading. Keep each option in its new section. Previous section aliases and the flat forms of moved options produce a migration error at startup.

- Move old signal, absolute/statistical strategy and speed-bin model values to `[filament_force]`. Rename `force_limit` to `oh_shit_force`, `dwell_s` to `jam_dwell_s`, and `persistence`, `file`, `profile`, `save_interval` to their `model_` names. Keep a `SAVE_CONFIG` force limit in `printer.cfg` without duplicating it in the include.
- If `first_layer_z_enabled` was true, move the Z settings to `[filament_force_z_adjust]` and remove the old switch. If it was false or absent, omit that section. Keep the existing `z_ownership_file` path in the base section even when Z correction is disabled.
- If old `diagnostic_enabled` or `enabled` was true, retain `[filament_force_diagnostic]` and remove the switch. Map flat `diagnostic_auto`, `diagnostic_match_speed`, `diagnostic_speed`, `diagnostic_max_extrusion`, `diagnostic_timeout` and `diagnostic_healthy_windows` to `auto`, `match_speed`, `speed`, `extrusion_distance`, `timeout` and `healthy_windows`. If diagnosis was disabled, omit the section. Move `auto_resume_*` and `recovery_verify_timeout` from the old recovery section into this section. Set `manual_recovery_layers` to the former `z_adjust_first_layers` used for early-layer recovery.
- Move the four `*_gcode` action templates to `[filament_force_gcode]`. Keep independently defined action macros.
- Drop `tare_mode`, `baseline_timeout_s`, `first_layer_z_max_force`, `first_layer_verify_windows`, `first_layer_min_improvement`, `diagnostic_force_limit`, `diagnostic_force_min`, `diagnostic_force_max`, `diagnostic_pulse_mm`, `diagnostic_pulses`, `diagnostic_baseline_span` and `diagnostic_max_pending_mm`. The online Z path verifies with the base detector. Second diagnosis uses the shared detector in place of the retired `filament_force_diagnostic_strategy` sections.
