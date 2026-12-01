# 配置参数参考

简体中文 | [English](CONFIGURATION.md)

首次堵头判断仅有硬力与统计两种核心算法；滑动时间滤波、E 距离窗、模型历史及确认计数详见 [首次堵头检测算法与配置](JAM_DETECTION.zh-CN.md).

按流程使用基础段 `[filament_force]`、可选的 `[filament_force_z_adjust]` 和 `[filament_force_diagnostic]`，并将动作放入独立配置段。以下默认值来自源码。仓库根目录的 [全功能示例](../filament_force.cfg) 显式启用了在线补偿、自动诊断和自动恢复，加载前按实机确认参数。受力单位为标定后的克力等效值（gf）。

## 连接与信号

| 参数 | 默认值 | 单位/约束 | 说明 | 运行时 SET |
|---|---|---|---|---|
| `sensor` | `load_cell_probe` | object | 已标定的称重对象，确认固件数据流接口。 | — |
| `extruder` | `extruder` | object | 用于读取 E 轴位置及热端的挤出机对象。 | — |
| `continuous_detection` | `True` | bool | 连续检测初始开关；空闲时不处于布防状态。 | ENABLE |
| `detection_length` | `7.0` | mm; >0 | 每个检测窗口的正向耗材进给距离，不是 XY 距离。 | ✓ |
| `min_e_speed` | `0.5` | mm/s; >0 | 参与评分的最低正向 E 轴速度。 | ✓ |
| `rolling_window` | `0.05` | s; >0 | 受力滑动均值时间窗。 | — |
| `poll_interval_ms` | `250` | ms; 50–2000 | 主机 E 轴位置轮询周期。 | — |
| `idle_reset_s` | `0.3` | s; >0 | 清除未完成窗口的空闲间隔。 | ✓ |
| `min_learn_s` | `1.5` | s; ≥0 | 空闲后首窗口最短时长；短线段同时跳过评分与学习。 | ✓ |
| `baseline_time` | `0.15` | s; >0 | 用于硬力标定停留时间计算和模型指纹。 | — |
| `baseline_max_span_g` | `100.0` | g; >0 | 基准力样本最大极差。 | — |
| `tare_duration` | `1.0` | s; >0，≤5 | 热态去皮采样时长。 | — |
| `tare_reference_g` | 未配置 | gf; 有符号 | 实测的热态卸载参考力，锁定前必填。 | — |
| `tare_reference_tolerance_g` | `100.0` | gf; >0 | 去皮均值与参考力允许的偏差。 | — |
| `sensor_timeout_s` | `2.0` | s; >0 | 数据流断流看门狗；保护暂停及升级。 | — |
| `sample_max_age_s` | `1.0` | s; >0 | 相对 MCU 估计打印时间的样本最大时延。 | — |
| `window_max_sample_gap_s` | `0.05` | s; >0 | 采样最大间隔，同时中断硬力持续时间证据。 | — |
| `window_min_samples` | `5` | count; ≥2 | 有效窗口最少样本数。 | — |

## 统计检测与保护

| 参数 | 默认值 | 单位/约束 | 说明 | 运行时 SET |
|---|---|---|---|---|
| `speed_bins` | `1.0, 2.0, 4.0, 7.0` | mm/s; strictly increasing >0 | E 轴速度分组内部边界，默认五组。 | ✓ |
| `history_n` | `16` | count; ≥5 | 每组及全局参考的滚动容量，应不小于学习成熟所需数量。 | ✓ |
| `min_learn_windows` | `5` | count; ≥2 | 模型成熟所需窗口数，并非层数。 | ✓ |
| `learn_from_layer` | `2` | 层号，≥1 | 开始接纳模型学习的层号。 | — |
| `min_delta_g` | `15.0` | g; >0 | 标准差绝对下限及 LOW 的均值下限。 | ✓ |
| `high_sigma` | `4.0` | ratio; >0 | 统计高力上限的标准差倍数。 | ✓ |
| `sigma_jam` | `True` | bool | 启用统计 HIGH 堵头，硬力阈值独立。 | ✓ |
| `statistical_strategy` | `statistical_force` | 检测器名称 | 统计评分策略。 | — |
| `drop_ratio` | `0.35` | ratio; 0–1 | LOW 相对阈值上限比例。 | ✓ |
| `runout_max_level_g` | `80.0` | g; ≥0 | LOW 绝对受力阈值上限。 | ✓ |
| `confirm_windows` | `3` | count; ≥1 | 触发前连续有效异常窗口数。 | ✓ |
| `recover_windows` | `2` | count; ≥1 | 清除疑似异常状态所需连续健康窗口。 | ✓ |
| `confirm_max_gap_s` | `30.0` | s; >0 | 长时间间断或时间倒退时清除确认计数。 | — |
| `oh_shit_force` | `4000.0` | g; >0 | 绝对力上限，必须实机验证，避免与 SAVE_CONFIG 重复定义。 | ✓ |
| `jam_dwell_s` | `0.15` | s; >0 | 有效硬力持续超限时长。 | — |

## 模型持久化与日志

| 参数 | 默认值 | 单位/约束 | 说明 | 运行时 SET |
|---|---|---|---|---|
| `model_persistence` | `True` | bool | 保存健康统计窗口。 | — |
| `model_file` | `~/printer_data/config/filament_force_model.json` | path | 基础文件路径；非默认 profile 附加哈希。 | — |
| `model_profile` | `default` | string | 探头结构、标定、材料或工艺改变时换标识，独立文件。 | — |
| `model_save_interval` | `60.0` | s; >0 | 定时保存周期；模型成熟及任务结束也保存。 | — |
| `debug_log` | `False` | bool | 详细窗口、跳过及验证日志仅写 klippy.log。 | ✓ |
| `quiet` | `False` | bool | 隐藏常规控制台提示，不隐藏保护触发和保存失败。 | ✓ |
| `z_ownership_file` | `~/printer_data/config/filament_force_z_ownership.json` | path | 独立坐标事务记录，未解决的所有权不可删除。 | — |

## 主动复进检查与事件

| 参数 | 默认值 | 单位/约束 | 说明 | 运行时 SET |
|---|---|---|---|---|
| `probe_retract_mm` | `3.0` | mm; >0 | 主动耗材存在检查回抽距离。 | ✓ |
| `probe_extra_prime_mm` | `0.2` | mm; ≥0 | 回抽后额外复进量。 | ✓ |
| `probe_spike_g` | `50.0` | g; >0 | 耗材存在判断最小受力变化量。 | ✓ |
| `probe_feedrate` | `30.0` | mm/s; >0 | 主动检查的 E 速度，程序乘60转换为 G-code F。 | ✓ |
| `event_enabled` | `True` | bool | 启用 Klippy 原生事件和状态日志。 | — |
| `event_window_s` | `30.0` | s; 1–60 | 事件前受力轨迹保留时长。 | — |
| `event_max_points` | `512` | count; 16–2048 | 返回受力保峰降采样点数上限。 | — |

### 热态去皮

1. 在目标打印温度、喷嘴浮空、挤出机构确认卸载的工况下，运行
   `FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1`，记录有符号读数。
2. 将实测值写入 `tare_reference_g`。在 `PRINT_START` 中，完成最后一次接触式探测并将喷嘴移至浮空位置后，
   在首次正向打印挤出前调用 `FILAMENT_FORCE_TARE CONFIRM=1`。
3. 普通暂停和堵头恢复沿用有效去皮。换刀或停放后空载需要重新验证去皮。
   旧指纹匹配的模型可读入待验证状态，通过正常打印窗口复验后才可用于诊断和恢复。

## 首层动态补偿

加入 `[filament_force_z_adjust]` 即启用，省略整段即为基础监控模式。启用前验证正向 Z 补偿会增大喷嘴间隙，且切片能提供可信层号。补偿后沿用基础段的检测窗口及 `recover_windows` 验证。

| 参数 | 默认值 | 单位与范围 | 用途 |
|---|---|---|---|
| `z_adjust_first_layers` | `1` | 层数，≥1 | 从第 1 层起允许补偿的层数。 |
| `first_layer_z_max_height` | 未设置 | mm，有限且 >0 | 可选的 G-code Z 高度上限。 |
| `first_layer_z_step` | `0.05` | mm，>0 且 ≤0.05 | 单次固定正向补偿量。 |
| `first_layer_z_max_total` | `0.15` | mm，>0 且 ≤0.2 | 累计补偿量上限。 |
| `first_layer_z_max_adjustments` | `3` | 次，1–10 | 单任务最大补偿次数。 |
| `first_layer_z_cooldown_s` | `10.0` | s，≥0 | 两次补偿的最短间隔。 |
| `z_adjust_statistical_strategy` | `force_error` | `force_error` 或 `fixed` | 统计高力补偿策略。绝对力路径采用固定步长。 |
| `z_adjust_force_slope_g_per_mm` | 未设置 | gf/mm，有限且 >0 | 实测力差与间隙斜率，使用 `force_error` 时必填。 |

## 二次浮空诊断与自动恢复

加入 `[filament_force_diagnostic]` 即启用故障暂停后的诊断。须实测整段排队挤出、温度、浮空间隙和出料路径。诊断沿用基础段的力阈值、持续时间和统计确认条件。默认三个有效的 7 mm 窗口至少需要 21 mm 可用进给，示例的 24 mm 仅供核对配置。普通 PAUSE 无法可靠取消已排队的原生 G1。[浮空诊断流程](DIAGNOSTIC.zh-CN.md)

| 参数 | 默认值 | 单位与范围 | 用途 |
|---|---|---|---|
| `auto` | `False` | bool | 确认浮空间隙后自动发起诊断。 |
| `match_speed` | `False` | bool | 匹配故障时速度，受配置速度限制。 |
| `speed` | `3.0` | mm/s，0.5–6 | E 轴进给速度。 |
| `extrusion_distance` | 必填 | mm，>0 且 ≤100 | 经实机验证的单条原生 G1 进给距离。 |
| `timeout` | `60.0` | s，>0 且 ≤180 | 本次诊断证据的时限。 |
| `healthy_windows` | `3` | 窗口数，≥1 | 诊断通过所需的可信健康窗口。 |
| `diagnostic_max_sample_gap_s` | `0.05` | s，>0 | 恢复前静止采样的最大间隔。 |
| `diagnostic_shutdown_on_limit` | `False` | bool | 恢复前静止采样超限时允许升级为停机。 |
| `auto_resume_enabled` | `False` | bool | 诊断通过后独立授权自动恢复。 |
| `manual_recovery_layers` | `1` | 层数，≥1 | 从第 1 层起必须人工恢复的层数。两项功能同时开启时，至少覆盖 `z_adjust_first_layers`。 |
| `auto_resume_max_attempts` | `2` | 次，1–5 | 自动恢复连续尝试预算。 |
| `auto_resume_job_max_attempts` | `10` | 次，1–100 | 单任务累计自动恢复预算。 |
| `auto_resume_verify_windows` | `3` | 窗口数，≥1 | 恢复验证所需健康窗口。 |
| `auto_resume_reset_s` | `60.0` | s，>0 | 重置连续预算所需的持续健康时间。 |
| `recovery_verify_timeout` | `60.0` | s，>0 | 恢复验证超时。 |

## G-code 动作

可选内联动作放在 `[filament_force_gcode]`，各项默认留空。自定义的 `[gcode_macro ...]` 保持独立。全功能示例包含恢复动作，使用前须验证本机 PAUSE/RESUME 路径。

| 参数 | 用途 |
|---|---|
| `runout_gcode` | 断料动作模板。 |
| `jam_gcode` | 首次堵头动作模板。 |
| `recover_gcode` | 故障恢复前的准备动作。 |
| `resume_gcode` | 默认故障恢复动作。自定义 `FILAMENT_FORCE_RESUME_ACTION` 优先。 |

## 旧配置迁移

升级前备份生效的 CFG、模型和 Z 账本。每个参数只写在新版指定的段。旧分段及已迁移的单段参数会在启动时报出迁移提示。

- 将旧信号、绝对力、统计高力、速度模型段并入 `[filament_force]`。把 `force_limit` 和 `dwell_s` 改为 `oh_shit_force` 和 `jam_dwell_s`，把 `persistence`、`file`、`profile`、`save_interval` 改为各自带 `model_` 前缀的名。若阈值由 `SAVE_CONFIG` 写入 `printer.cfg`，include 中保持省略。
- 原 `first_layer_z_enabled` 为真时将 Z 参数移入 `[filament_force_z_adjust]`，删除旧开关。原值为假或缺省时省略该段。已有 `z_ownership_file` 路径继续保留在基础段。
- 原 `diagnostic_enabled` 或 `enabled` 为真时保留 `[filament_force_diagnostic]`，删除旧开关。旧主段的 `diagnostic_auto`、`diagnostic_match_speed`、`diagnostic_speed`、`diagnostic_max_extrusion`、`diagnostic_timeout`、`diagnostic_healthy_windows` 对应 `auto`、`match_speed`、`speed`、`extrusion_distance`、`timeout`、`healthy_windows`。原先关闭时省略整段。把 `auto_resume_*` 和 `recovery_verify_timeout` 从旧恢复段移到这里，`manual_recovery_layers` 按此前用于早期层恢复限制的 `z_adjust_first_layers` 设置。
- 将四个 `*_gcode` 模板移入 `[filament_force_gcode]`，各独立动作宏照常保留。
- 移除退役参数 `tare_mode`、`baseline_timeout_s`、`first_layer_z_max_force`、`first_layer_verify_windows`、`first_layer_min_improvement`、`diagnostic_force_limit`、`diagnostic_force_min`、`diagnostic_force_max`、`diagnostic_pulse_mm`、`diagnostic_pulses`、`diagnostic_baseline_span`、`diagnostic_max_pending_mm`。在线补偿沿用基础检测验证，浮空诊断沿用同一个检测器，移除旧 `filament_force_diagnostic_strategy` 段。

## 调试及硬件变更

```ini
# 合入已有 [filament_force]，不要重复添加段名
model_persistence: True
model_profile: PEEK_probe_v2
debug_log: True
quiet: False
```

`model_profile` 示例仅适用于新硬件配置，非默认标识生成独立哈希文件；实际路径由 `FILAMENT_FORCE_QUERY` 给出。探头结构或增益改变时先验证标定、热态基线、数据间隔及安全载荷，重新学习。旧模型可能因新增采样指纹被判 incompatible。不要用放宽保护阈值来掩盖噪声或采样丢失。冷挤出标定是可选的高负载试验，不是首次使用要求。

```gcode
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
FILAMENT_FORCE_QUERY
```

SET 为运行时调整，重启后按 CFG 加载。详细日志使用 `filament_force ev=window`（raw_g、mean_g、stdev_g、z、kind、learned、streak、skip 等），同时有 skip、model_validate、trip 等记录。成熟时控制台提示并触发保存；quiet 关闭常规提示但不关闭故障日志。检查 model_state、pending_validation、model_save、model_save_error、window_quality、invalid_windows、Z 所有权。待处理故障不得 RESET。Z 记录异常应人工核对坐标，不能靠删除文件或 ACK 强制继续。

故障暂停与恢复宏详见 [暂停恢复](RECOVERY.zh-CN.md)，事件组件见 [事件](EVENTS.zh-CN.md)，算法见 [原理](JAM_DETECTION.zh-CN.md)。自动恢复允许经过实测的 resume_gcode 或自定义 RESUME_ACTION；强生命周期命令不得递归调用自身动作宏。


运行时 SET 列：✓ 表示可通过 FILAMENT_FORCE_SET 调整；— 表示需 CFG/重启。运行时修改指纹参数可能导致保存模型与未修改 CFG 不兼容。采样或历史参数变化可能重建历史；不要重置未解决故障。
