# 配置参数参考

简体中文 | [English](CONFIGURATION.md)

首次堵头判断仅有硬力与统计两种核心算法；滑动时间滤波、E 距离窗、模型历史及确认计数详见 [首次堵头检测算法与配置](JAM_DETECTION.zh-CN.md).

适用于 PR #6/#7 整合后的 v0.2 框架。以下为源码默认值，不是针对所有机器的安全推荐值。所有参数位于 `[filament_force]`；除模板外均可直接配置，已有配置只需按需合并。数值单位 g 指传感器标定后的克力等效读数，不是牛顿。E 速度为耗材进给速度。不要覆盖已有 CFG 或重复定义 SAVE_CONFIG 项。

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
| `baseline_time` | `0.15` | s; >0 | 静止基准力采集时长。 | — |
| `baseline_max_span_g` | `100.0` | g; >0 | 基准力样本最大极差。 | — |
| `baseline_timeout_s` | `3.0` | s; >0 | 正向挤出等待有效基准力的超时。 | — |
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
| `min_delta_g` | `15.0` | g; >0 | 标准差绝对下限及 LOW 的均值下限。 | ✓ |
| `high_sigma` | `4.0` | ratio; >0 | 统计高力上限的标准差倍数。 | ✓ |
| `sigma_jam` | `True` | bool | 启用统计 HIGH 堵头，硬力阈值独立。 | ✓ |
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

## 浮空诊断

| 参数 | 默认值 | 单位/约束 | 说明 | 运行时 SET |
|---|---|---|---|---|
| `diagnostic_enabled` | `False` | bool | 允许监督诊断，默认关闭。 | — |
| `diagnostic_auto` | `False` | bool | 仅在明确浮空授权后自动诊断。 | — |
| `diagnostic_match_speed` | `False` | bool | 在配置速度上限和最低速度内匹配故障速度。 | — |
| `diagnostic_force_limit` | `0.0` | g; ≥0 | 诊断需实测安全力上限；零不是已标定限制。 | — |
| `diagnostic_force_min` | `0.0` | g; ≥0 | 人工备用下限，不能授权自动恢复。 | — |
| `diagnostic_force_max` | `0.0` | g; ≥0 | 人工备用上限，必须小于标定上限。 | — |
| `diagnostic_speed` | `3.0` | mm/s; 0.5–6 | 诊断 E 轴进给速度。 | — |
| `diagnostic_pulse_mm` | `0.5` | mm; 0.5–3 | 最小脉冲长度；实际为 max(最小长度, 速度×0.5 s)。 | — |
| `diagnostic_pulses` | `3` | count; 2–3 | 诊断脉冲次数。 | — |
| `diagnostic_baseline_span` | `30.0` | g; >0 | 诊断静止基准力最大极差。 | — |
| `diagnostic_max_sample_gap_s` | `0.05` | s; >0 | 诊断采样覆盖的最大间隔。 | — |
| `diagnostic_shutdown_on_limit` | `True` | bool | 诊断超限请求主机停机，不是瞬时硬件联锁。 | — |

## 恢复与首层补偿

| 参数 | 默认值 | 单位/约束 | 说明 | 运行时 SET |
|---|---|---|---|---|
| `auto_resume_enabled` | `False` | bool | 自动恢复显式启用，须验证硬件和宏。 | — |
| `auto_resume_max_attempts` | `2` | count; 1–5 | 普通自动恢复连续重试预算。 | — |
| `auto_resume_job_max_attempts` | `10` | count; 1–100 | 单任务累计自动恢复预算，含首层。 | — |
| `auto_resume_reset_s` | `60.0` | s; >0 | 持续健康检测时间达到后重置连续预算。 | — |
| `auto_resume_verify_windows` | `3` | count; ≥1 | 普通恢复验证所需健康窗口。 | — |
| `recovery_verify_timeout` | `60.0` | s; >0 | 恢复验证超时。 | — |
| `first_layer_z_enabled` | `False` | bool | 显式开启首层固定步长补偿。 | — |
| `first_layer_z_step` | `0.02` | mm; >0 and ≤0.05 | 正向补偿量，须验证真实间隙方向。 | — |
| `first_layer_z_max_adjustments` | `3` | count; 1–10 | 最大补偿次数。 | — |
| `first_layer_z_max_total` | `0.06` | mm; >0 and ≤0.2 | 累计补偿量上限。 | — |
| `first_layer_z_cooldown_s` | `10.0` | s; ≥0 | 补偿冷却间隔。 | — |
| `first_layer_z_max_height` | `0.60` | mm; >0 | 首层资格最大 Z 高度。 | — |
| `first_layer_z_max_force` | `2000.0` | g; >0 | 补偿资格受力限制，按设备验证。 | — |
| `first_layer_verify_windows` | `2` | count; ≥1 | 首层补偿后恢复验证窗口数。 | — |
| `first_layer_min_improvement` | `0.15` | ratio; >0 and ≤1 | 再次补偿所需归一化高力改善比例。 | — |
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
| `runout_gcode` | `(empty)` | G-code | 可选断料模板。 | — |
| `jam_gcode` | `(empty)` | G-code | 可选旧堵头模板。 | — |
| `recover_gcode` | `(empty)` | G-code | 可选恢复准备模板，验证运动。 | — |
| `resume_gcode` | `(empty)` | G-code | 可选默认恢复动作模板，验证 PAUSE_STATE 恢复。 | — |

## 调试及硬件变更

```ini
# 合入已有 [filament_force]，不要重复添加段名
model_persistence: True
model_profile: PEEK_probe_v2
debug_log: True
quiet: False
diagnostic_enabled: False
diagnostic_auto: False
auto_resume_enabled: False
first_layer_z_enabled: False
```

`model_profile` 示例仅适用于新硬件配置，非默认标识生成独立哈希文件；实际路径由 `FILAMENT_FORCE_QUERY` 给出。探头结构或增益改变时先验证标定、热态基线、数据间隔及安全载荷，重新学习。旧模型可能因新增采样指纹被判 incompatible。不要用放宽保护阈值来掩盖噪声或采样丢失。冷挤出标定是可选的高负载试验，不是首次使用要求。

```gcode
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
FILAMENT_FORCE_QUERY
```

SET 为运行时调整，重启后按 CFG 加载。详细日志使用 `filament_force ev=window`（raw_g、mean_g、stdev_g、z、kind、learned、streak、skip 等），同时有 skip、model_validate、trip 等记录。成熟时控制台提示并触发保存；quiet 关闭常规提示但不关闭故障日志。检查 model_state、pending_validation、model_save、model_save_error、window_quality、invalid_windows、Z 所有权。待处理故障不得 RESET。Z 记录异常应人工核对坐标，不能靠删除文件或 ACK 强制继续。

故障暂停与恢复宏详见 [暂停恢复](RECOVERY.zh-CN.md)，事件组件见 [事件](EVENTS.zh-CN.md)，算法见 [原理](JAM_DETECTION.zh-CN.md)。自动恢复允许经过实测的 resume_gcode 或自定义 RESUME_ACTION；强生命周期命令不得递归调用自身动作宏。


运行时 SET 列：✓ 表示可通过 FILAMENT_FORCE_SET 调整；— 表示需 CFG/重启。运行时修改指纹参数可能导致保存模型与未修改 CFG 不兼容。采样或历史参数变化可能重建历史；不要重置未解决故障。
