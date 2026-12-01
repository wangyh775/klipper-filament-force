# 安装与升级

简体中文 | [English](INSTALL.md) · [首页](../README.zh-CN.md)

![插件链接、示例复制及 include 路径](media/zh-CN/installation-paths.svg)

## 安装

使用 Klippy 服务账号、兼容的 Klipper/Kalico 源码，以及已标定的 `[load_cell_probe]` 或 `[load_cell]`。打印结束后再安装。

```sh
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
# 自定义打印机配置目录
./install.sh ~/klipper --config-dir ~/printer_2_data/config
```

如果源码位于 `~/kalico` 或其他路径，传入实际目录。安装器会链接插件、清除旧 shim 和字节码，并将 `filament_force.cfg` 自动复制到 `~/printer_data/config`，也可用 `--config-dir` 指定目录。非交互执行也会复制，目标文件已存在时保留原文件。

复制的是全功能示例，已启用在线 Z 补偿、自动浮空诊断和自动恢复。按[配置手册](CONFIGURATION.zh-CN.md)填写实测参数并验证后再加载。只开基础监控时，省略 Z 补偿和诊断两个可选段。配置就绪后，在生效的 `printer.cfg` 加入下列 include，再在空闲时重启。

```ini
[include filament_force.cfg]
```

## 升级与回滚

先备份正在使用的 CFG、挤出力模型和 Z 账本。按[迁移说明](#旧配置迁移)迁移，再执行 `git pull --ff-only` 和安装脚本。重启前确认生效 CFG 已改为新格式，原先关闭的功能保持缺段。Git 拉取会保留已有 CFG，这次布局变更应手动升级，便于先迁移再重启。

重启后执行 `FILAMENT_FORCE_QUERY`。回滚时在空闲状态切回已验证提交、重跑安装器，并恢复对应 CFG 和模型备份后重启。Z 账本用于核对偏移，需妥善保留。

### 旧配置迁移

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

## 可选 Moonraker 通知组件

```bash
cd ~/klipper-filament-force
./install.sh ~/klipper --moonraker-dir ~/moonraker
```

路径按实际 Klipper/Kalico、Moonraker 源码目录替换。安装器将独立组件软链接到 moonraker/components，不修改核心源码、不自动编辑配置。空闲时在 moonraker.conf 加入下列配置并重启 Moonraker。

```ini
[filament_force_events]
```

```bash
sudo systemctl restart moonraker
```

订阅和投递约定见[事件协议](EVENTS.zh-CN.md)。
