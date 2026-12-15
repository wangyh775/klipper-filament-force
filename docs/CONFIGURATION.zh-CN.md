# filament_force 参考手册

简体中文 | [English](CONFIGURATION.md) · [首页](../README.zh-CN.md)

本手册集中收录配置段、G-code 动作宏和控制台命令。每个配置段先给带简短注释的完整 INI，再按用途详细解释参数。

- [`[filament_force]` 基础配置与首次堵头](#filament_force)
- [`[filament_force_z_adjust]` 首层动态补偿](#filament_force_z_adjust)
- [`[filament_force_diagnostic]` 二次浮空诊断与自动恢复](#filament_force_diagnostic)
- [`[filament_force_gcode]` 和独立宏](#filament_force_gcode)
- [G-code 宏](#g-code-宏)
- [命令参考](#命令参考)
- [旧配置归档](../CHANGELOG.md#旧配置迁移)

**只做基础监控时，使用 `[filament_force]`。** 加入 Z 补偿段或浮空诊断段即启用对应功能。下文的 INI 展示实际写法。源码默认与示例值有差异时，参数说明会明确标出。仓库的[全功能示例](../filament_force_full.cfg)同时开启在线补偿、自动诊断和自动恢复，加载前按实机验证。

力值单位 `gf` 表示标定后的克力。E 距离与 E 速度指耗材的进给距离和速度。

## [filament_force]

基础段负责称重采样、热态去皮、首次堵头和断料检测。下面给出完整的 `[filament_force]`。热态参考力填入实测值，硬力阈值根据实机标定决定是否显式填写。

```ini
[filament_force]
# 已标定的称重传感器对象
sensor: load_cell_probe
# 用于读取 E 轴位置和热端状态的挤出机
extruder: extruder
# 启动时开启连续监控
continuous_detection: True

# 热态浮空且卸载时的有符号实测力，单位 gf
# tare_reference_g: <实测有符号参考力>
# 热态去皮采样时长，单位 s
tare_duration: 1.0
# 去皮均值与参考力的最大允许偏差，单位 gf
tare_reference_tolerance_g: 100.0
# 去皮采样的最大允许极差，单位 gf
baseline_max_span_g: 100.0
# 硬力标定停留时间的计算参数，单位 s
baseline_time: 0.15

# 绝对力阈值，单位 gf，使用实机标定值
# oh_shit_force: 4000.0
# 绝对力持续超限多久才确认，单位 s
jam_dwell_s: 0.15
# 开启统计高力堵头检测
model_learning: True
sigma_jam: True
runout_detection: True
# 用于评分的统计检测器
statistical_strategy: statistical_force
# 统计高力阈值的标准差倍数
high_sigma: 4.0
# 统计标准差下限及低力参考均值下限，单位 gf
min_delta_g: 15.0
# 确认堵头需要连续多少个高力窗口
confirm_windows: 3
# 两个有效观测之间允许保留计数的最大间隔，单位 s
confirm_max_gap_s: 30.0
# 清除疑似异常或确认补偿有效所需的健康窗口数
recover_windows: 2

# 每个评分窗口需要的正向耗材进给距离，单位 mm
detection_length: 7.0
# 受力滑动平均时长，单位 s
rolling_window: 0.05
# 参与评分的最低正向进给速度，单位 mm/s
min_e_speed: 0.5
# 读取 E 轴指令位置的间隔，单位 ms
poll_interval_ms: 250
# 空闲多久后清除未完成窗口，单位 s
idle_reset_s: 0.3
# 空闲后首个窗口参与评分和学习所需的最短时长，单位 s
min_learn_s: 1.5
# 有效窗口需要的最少受力样本数
window_min_samples: 5
# 相邻受力样本允许的最大时间间隔，单位 s
window_max_sample_gap_s: 0.05
# 可用受力样本的最大时延，单位 s
sample_max_age_s: 1.0
# 称重数据断流多久后触发保护，单位 s
sensor_timeout_s: 2.0
protection_pause_timeout_s: 2.0

# E 轴进给速度分组的边界，单位 mm/s
speed_bins: 1.0, 2.0, 4.0, 7.0
# 每组和全局模型的历史窗口容量
history_n: 16
# 模型成熟所需的有效窗口数
min_learn_windows: 5
# 开始接纳学习窗口的层号
learn_from_layer: 2
# 保存健康模型供重启后验证
model_persistence: True
# 模型文件的基础路径
model_file: ~/printer_data/config/filament_force_model.json
# 区分不同材料、喷嘴或工艺的模型标识
model_profile: default
# 定期保存模型的间隔，单位 s
model_save_interval: 60.0

# 低力断料判定的相对阈值上限
drop_ratio: 0.35
# 低力断料判定的绝对阈值上限，单位 gf
runout_max_level_g: 80.0
# 主动耗材检查的回抽距离，单位 mm
probe_retract_mm: 3.0
# 回抽后额外复进的距离，单位 mm
probe_extra_prime_mm: 0.2
# 判断耗材存在所需的最小力变化，单位 gf
probe_spike_g: 50.0
# 主动耗材检查的 E 轴速度，单位 mm/s
probe_feedrate: 30.0

# 记录检测窗口和模型验证的详细日志
debug_log: False
# 隐藏常规控制台提示
quiet: False
# 发布 Klippy 原生事件并记录事件状态
event_enabled: True
# 保留事件发生前的受力轨迹时长，单位 s
event_window_s: 30.0
# 事件轨迹降采样后的最大点数
event_max_points: 512
# 记录插件所加 Z 偏移的账本路径
z_ownership_file: ~/printer_data/config/filament_force_z_ownership.json
```

### 设备与监控开关

- `sensor` 已标定的称重对象。默认 `load_cell_probe`。
- `extruder` 读取 E 轴指令位置及热端状态的挤出机对象。默认 `extruder`。
- `continuous_detection` 启动时开启监控。运行时可用 FILAMENT_FORCE_SET ENABLE=0 或 ENABLE=1。默认 `True`。

### 热态去皮

- `tare_reference_g` 热态、喷嘴浮空且挤出机构卸载时，实测的有符号参考力，单位 gf。默认未设置。正式打印前锁定去皮时必填。
- `tare_duration` 去皮采样时长，单位 s，范围为 `0 < 值 ≤ 5`。默认 `1.0`。
- `tare_reference_tolerance_g` 采样均值相对 tare_reference_g 允许的偏差，单位 gf，取正值。默认 `100.0`。
- `baseline_max_span_g` 去皮采样内最大值与最小值允许相差的克力，取正值。默认 `100.0`。
- `baseline_time` 用于计算硬力标定时的停留时间，单位 s，取正值。它也是模型指纹的一部分。默认 `0.15`。

在目标打印温度下，确认喷嘴浮空、挤出机构卸载，然后运行 `FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1`，把有符号读数写入 `tare_reference_g`。每次打印在最后一次接触式探测完成、喷嘴移到浮空位置后、首次正向挤出前调用 `FILAMENT_FORCE_TARE CONFIRM=1`。暂停和故障恢复沿用有效去皮。换刀或空停靠后按[用户手册](USER_GUIDE.zh-CN.md)重新确认。

### 首次堵头检测

绝对力路径用持续超限时间确认。统计路径用连续高力窗口确认。两条路径的门控与时序见[首次堵头检测](JAM_DETECTION.zh-CN.md)。

- `oh_shit_force` 相对去皮基准的绝对力阈值，单位 gf，取正值。4000 是源码默认值，机器阈值须实测。若 SAVE_CONFIG 已把实测值写入 printer.cfg，include 文件中保持省略。默认 `4000.0`。
- `jam_dwell_s` 绝对力连续超限多久才触发，单位 s，取正值。默认 `0.15`。
- `model_learning` 控制速度组及全局断料参考的更新。默认 `True`。关闭后仍可检查已有参考。若需冷启动时不读旧模型，同时关闭 `model_persistence` 并重启。
- `runout_detection` 控制统计低力断料暂停，默认 `True`。关闭后低力仍用于排除不健康的学习及恢复窗口。
- `sigma_jam` 开启统计高力堵头检测。绝对力检测独立运行。默认 `True`。
- `statistical_strategy` 用于统计评分的检测器名称。默认 `statistical_force`。
- `high_sigma` 统计高力阈值的标准差倍数，取正值。增大后更难达到高力阈值。默认 `4.0`。
- `min_delta_g` 统计计算的标准差绝对下限，也用于判断低力的参考均值下限，单位 gf，取正值。默认 `15.0`。
- `confirm_windows` 确认堵头所需的连续有效高力窗口数，至少为 1。默认 `3`。
- `confirm_max_gap_s` 相邻有效观测允许的最大间隔，单位 s，取正值。超出间隔或时间戳倒退时，清除已有确认计数。默认 `30.0`。
- `recover_windows` 清除疑似异常和验证在线 Z 补偿所需的连续健康窗口数，至少为 1。默认 `2`。

### 采样与检测窗口

- `detection_length` 形成一个评分窗所需的耗材正向进给距离，单位 mm，取正值。默认 `7.0`。
- `rolling_window` 受力滑动平均的时间窗，单位 s，取正值。默认 `0.05`。
- `min_e_speed` 参与评分的最低正向进给速度，单位 mm/s，取正值。默认 `0.5`。
- `poll_interval_ms` 轮询 E 轴指令位置的间隔，单位 ms，范围为 [50, 2000]。默认 `250`。
- `idle_reset_s` 空闲超过这段时间后清除未完成的窗口，单位 s，取正值。默认 `0.3`。
- `min_learn_s` 空闲后第一个窗口的最短时长，单位 s，允许为 0。窗口短于此值时跳过本窗评分和学习。默认 `1.5`。
- `window_min_samples` 有效窗口所需的最小样本数，至少为 2。默认 `5`。
- `window_max_sample_gap_s` 相邻采样的最大允许间隔，单位 s，取正值。超出此值时也会中断绝对力超限的持续计时。默认 `0.05`。
- `sample_max_age_s` 相对 MCU 估计打印时间的最大样本时延，单位 s，取正值。默认 `1.0`。
- `protection_pause_timeout_s` 从请求保护暂停到升级停机的时限，正秒数，省略时沿用 `sensor_timeout_s`。
- `sensor_timeout_s` 断流看门狗时限，单位 s，取正值。超时触发保护流程。默认 `2.0`。

[保护流程](JAM_DETECTION.zh-CN.md#独立保护)说明了断流、采样失效和保护升级的条件。

### 模型学习与保存

- `speed_bins` 速度分组的内部边界，单位 mm/s，要求正值且严格递增。默认四个边界把 E 轴进给分为五组。默认 `1.0, 2.0, 4.0, 7.0`。
- `history_n` 每个速度组和全局模型的滚动历史容量，至少为 5，并应容纳成熟所需窗口数。默认 `16`。
- `min_learn_windows` 模型成熟所需的有效窗口数，至少为 2。默认 `5`。
- `learn_from_layer` 开始接纳模型学习的层号，至少为 1。前几层可使用已有的可信模型。默认 `2`。
- `model_persistence` 保存健康受力样本，供重启后读回并验证。默认 `True`。
- `model_file` 模型文件基础路径。默认 `~/printer_data/config/filament_force_model.json`。
- `model_profile` 模型标识。非默认标识对应独立文件，实际路径可用 FILAMENT_FORCE_QUERY 查询。默认 `default`。
- `model_save_interval` 定期保存间隔，单位 s，取正值。模型成熟及任务结束时也会保存。默认 `60.0`。

更换材料、喷嘴、打印温度或称重机构后，重新验证去皮和安全载荷，再用独立的 `model_profile` 学习。读回的旧参考通过打印窗口校验后才参与诊断和恢复。详见[挤出力模型](JAM_DETECTION.zh-CN.md)。

### 断料与主动耗材检查

- `drop_ratio` 低力判定的相对上限比例，范围为 [0, 1]。默认 `0.35`。
- `runout_max_level_g` 低力判定的绝对受力上限，单位 gf，允许为 0。默认 `80.0`。
- `probe_retract_mm` 主动耗材检查的回抽距离，单位 mm，取正值。默认 `3.0`。
- `probe_extra_prime_mm` 回抽后额外复进的距离，单位 mm，允许为 0。默认 `0.2`。
- `probe_spike_g` 判断耗材存在所需的最小受力变化，单位 gf，取正值。默认 `50.0`。
- `probe_feedrate` 主动检查时的 E 轴速度，单位 mm/s，取正值。插件乘以 60 后传给 G-code 的 F。默认 `30.0`。

### 日志、事件与 Z 偏移账本

- `debug_log` 将窗口、跳过原因和模型验证的详情写入 klippy.log。默认 `False`。
- `quiet` 隐藏常规控制台提示。保护触发及保存失败仍会报告。默认 `False`。
- `event_enabled` 启用 Klippy 原生事件与状态记录。默认 `True`。
- `event_window_s` 保留事件前的受力轨迹时长，单位 s，范围为 [1, 60]。默认 `30.0`。
- `event_max_points` 轨迹保峰降采样后的最大点数，范围为 [16, 2048]。默认 `512`。
- `z_ownership_file` 插件施加的 Z 偏移账本。关闭补偿段后仍保留原有路径，供坐标核对。默认 `~/printer_data/config/filament_force_z_ownership.json`。

## [filament_force_z_adjust]

**加入此段即启用前几层的在线 Z 补偿。** 启用前确认切片提供可信层号，且正向 Z 补偿会增大喷嘴间隙。补偿生效后，插件重新用基础段的检测窗口和 `recover_windows` 验证效果。

```ini
[filament_force_z_adjust]
# 从第 1 层起允许补偿的层数
z_adjust_first_layers: 1
# 允许触发补偿的 G-code Z 高度上限，单位 mm
first_layer_z_max_height: 0.60
# 单次固定补偿量，单位 mm
first_layer_z_step: 0.05
# 单次打印的累计补偿上限，单位 mm
first_layer_z_max_total: 0.15
# 单次打印最多补偿几次
first_layer_z_max_adjustments: 3
# 两次补偿之间的最短间隔，单位 s
first_layer_z_cooldown_s: 10.0
# 统计高力时选固定步长或按力差补偿
z_adjust_statistical_strategy: fixed
# 按力差补偿时填写实测斜率，单位 gf/mm
# z_adjust_force_slope_g_per_mm: <实测斜率>
```

- `z_adjust_first_layers` 从第 1 层起允许补偿的层数，至少为 1。默认 `1`。
- `first_layer_z_max_height` 允许触发补偿的 G-code Z 高度上限，单位 mm，要求有限且大于 0。默认未设置，此时按层数等其余条件判断。填写 0.60 时，Z 高于 0.60 mm 将阻止触发补偿。
- `first_layer_z_step` 单次固定正向补偿量，单位 mm，范围为 `0 < 值 ≤ 0.05`。绝对力超限采用固定步长。统计高力选择 fixed 时也使用此值。默认 `0.05`。
- `first_layer_z_max_total` 单次打印允许累计施加的补偿量，单位 mm，范围为 `0 < 值 ≤ 0.20`。默认 `0.15`。
- `first_layer_z_max_adjustments` 一次打印允许补偿的次数，范围为 [1, 10]。默认 `3`。
- `first_layer_z_cooldown_s` 两次补偿之间的最短间隔，单位 s，允许为 0。默认 `10.0`。
- `z_adjust_statistical_strategy` 统计高力的补偿策略。force_error 按受力差计算，fixed 使用固定步长。选择 `force_error` 时必须填写实测斜率。上面的配置显式选择 `fixed`。默认 `force_error`。
- `z_adjust_force_slope_g_per_mm` 力差与间隙的实测斜率，单位 gf/mm，要求有限且大于 0。默认未设置。

## [filament_force_diagnostic]

**加入此段即开放故障暂停后的二次浮空诊断。** 诊断要求插件已取得暂停所有权、浮空间隙已确认。它复用基础段的力阈值、超限时间和统计确认规则，使用本次诊断自己的计数。停车与浮空准备见[诊断操作指南](DIAGNOSTIC.zh-CN.md)。

```ini
[filament_force_diagnostic]
# 二次诊断的整段挤出距离，单位 mm，须实机验证
extrusion_distance: 24.0
# 确认浮空间隙后自动发起诊断
auto: True
# 尝试匹配故障时的进给速度
match_speed: False
# 诊断进给速度或匹配速度的上限，单位 mm/s
speed: 3.0
# 本次诊断证据的时限，单位 s
timeout: 60.0
# 诊断通过需要的可信健康窗口数
healthy_windows: 3

# 独立授权在诊断通过后自动恢复
auto_resume_enabled: True
# 从第 1 层起需要人工恢复的层数
manual_recovery_layers: 1
# 连续自动恢复的尝试次数上限
auto_resume_max_attempts: 2
# 单次打印累计自动恢复的次数上限
auto_resume_job_max_attempts: 10
# 恢复后通过验证需要的健康窗口数
auto_resume_verify_windows: 3
# 重置连续恢复预算所需的健康打印时长，单位 s
auto_resume_reset_s: 60.0
# 恢复后收集验证证据的时限，单位 s
recovery_verify_timeout: 60.0
# 恢复前静止采样允许的最大样本间隔，单位 s
diagnostic_max_sample_gap_s: 0.05
# 恢复前静止采样超限时允许升级为停机
diagnostic_shutdown_on_limit: False
```

### 浮空诊断

- `extrusion_distance` 必填。单条原生 G1 的进给距离，单位 mm，范围为 `0 < 值 ≤ 100`。按机台和出料路径验证整段运动。普通 PAUSE 无法可靠取消已排队的 G1。启动时和诊断前都会检查距离是否达到 `detection_length × max(confirm_windows, healthy_windows)`。默认需要三个 7 mm 窗口，至少 21 mm 有效进给。全功能示例的 24 mm 是填写示例，须考虑实际可用窗口和余量。
- `auto` 明确确认浮空间隙后自动发起诊断。设为 `False` 时由操作者发起。默认 `False`。
- `match_speed` 尝试使用故障发生时的进给速度，以 speed 为上限。默认 `False`。
- `speed` 诊断的 E 轴进给速度，单位 mm/s，范围为 [0.5, 6]。默认 `3.0`。
- `timeout` 诊断证据时限，单位 s，范围为 `0 < 值 ≤ 180`。启动时要求此值大于 `extrusion_distance / speed + 1`。启用 `match_speed` 后若实际诊断速度较低，挤出前会按实际速度重新检查。超时使证据失效。默认 `60.0`。
- `healthy_windows` 诊断通过所需的可信健康窗口数，至少为 1。默认 `3`。

### 诊断后的自动恢复

以下参数位于 `[filament_force_diagnostic]` 段末尾。上面的全功能写法显式打开了自动诊断和自动恢复。自动诊断由 `auto` 控制，诊断通过后是否自动续打由 `auto_resume_enabled` 独立控制。启用自动恢复前，需要实测 `resume_gcode` 或自定义恢复宏。

- `auto_resume_enabled` 允许通过浮空诊断并满足运行时条件后自动恢复。默认 `False`。
- `manual_recovery_layers` 从第 1 层起要求人工恢复的层数，至少为 1。自动恢复和 Z 补偿都启用时，该值至少应覆盖 z_adjust_first_layers。默认 `1`。
- `auto_resume_max_attempts` 连续自动恢复尝试预算，范围为 [1, 5]。默认 `2`。
- `auto_resume_job_max_attempts` 同一打印任务累计的自动恢复预算，范围为 [1, 100]。默认 `10`。
- `auto_resume_verify_windows` 恢复验证所需的健康窗口数，至少为 1。默认 `3`。
- `auto_resume_reset_s` 持续健康打印多久后重置连续恢复预算，单位 s，取正值。默认 `60.0`。
- `recovery_verify_timeout` 恢复后收集验证证据的时限，单位 s，取正值。默认 `60.0`。
- `diagnostic_max_sample_gap_s` 恢复前静止采样允许的相邻样本最大间隔，单位 s，取正值。默认 `0.05`。
- `diagnostic_shutdown_on_limit` 恢复前静止采样超限时允许升级为停机。默认继续按暂停保护处理。默认 `False`。

暂停所有权、早期层门控和失败处置见[暂停与恢复](DIAGNOSTIC.zh-CN.md)。

## [filament_force_gcode]

此段放内联动作。每个模板都是可选的，默认留空。下面是四种动作的完整写法，可以按需采用。

```ini
[filament_force_gcode]
# 判定断料后执行的动作
runout_gcode:
    {action_respond_info("Filament force: runout on T" ~ params.TOOL)}
# 首次堵头确认暂停后执行的动作
jam_gcode:
    {action_respond_info("Filament force: " ~ params.MSG)}
# 故障恢复前执行的准备动作
recover_gcode:
    {action_respond_info("Filament force: checking recovery for T" ~ params.TOOL)}
# 插件默认调用的恢复动作
resume_gcode:
    {% if params.VELOCITY %}
        RESUME VELOCITY={params.VELOCITY}
    {% else %}
        RESUME
    {% endif %}
```

| 模板 | 执行时机 | 可读取的参数 |
|---|---|---|
| `runout_gcode` | 判定断料后的动作 | `TOOL`、`REASON`、`MSG`、`TARGET` |
| `jam_gcode` | 堵头暂停已确认，浮空准备宏即将执行 | `TOOL`、`REASON`、`MSG`、`TARGET` |
| `recover_gcode` | 插件管理的故障恢复前，执行准备动作 | `TOOL`、`REASON`、`MSG`、`TARGET` |
| `resume_gcode` | 默认故障恢复动作，省略时调用 Klipper 的 `RESUME` | `VELOCITY`，未传入时为空字符串 |

配置了 `FILAMENT_FORCE_RESUME_ACTION` 时，它优先于 `resume_gcode`。恢复动作必须走已实测的暂停状态恢复路径。

## G-code 宏

### 暂停和恢复动作

这两个宏用来适配已有的机台暂停和恢复动作。保持各自独立的 `[gcode_macro ...]` 段。省略时插件提供默认实现。

```ini
# 通过 Klipper 底层动作确认故障暂停
[gcode_macro FILAMENT_FORCE_PAUSE_ACTION]
gcode:
    PAUSE

# 调用已验证的底层恢复动作并转发可选速度
[gcode_macro FILAMENT_FORCE_RESUME_ACTION]
gcode:
    {% if 'VELOCITY' in params %}
        RESUME VELOCITY={params.VELOCITY}
    {% else %}
        RESUME
    {% endif %}
```

- `FILAMENT_FORCE_PAUSE_ACTION` 由插件发起故障暂停时调用，接收 `REASON`。这个动作应使 Klipper 确认暂停。
- `FILAMENT_FORCE_RESUME_ACTION` 由插件恢复故障暂停时调用，接收 `MODE`、`REASON` 和可选的 `VELOCITY`。这个动作应恢复原有的暂停状态和位置。
- 这两段调用底层 `PAUSE` 或 `RESUME`。宏链中应避免回调 `FILAMENT_FORCE_PAUSE` 或 `FILAMENT_FORCE_RESUME`，以免形成递归。普通暂停也继续由 Klipper 的 `PAUSE` 和 `RESUME` 管理。

### 浮空诊断动作

这两个独立宏分别对应暂停后的准备动作和二次确认后的处置。示例只发送提示。停车位置、废料路径和清堵动作由机台配置确定。

```ini
# 堵头暂停后准备浮空诊断，此例只提示
[gcode_macro FILAMENT_FORCE_JAM_ACTION]
gcode:
    {action_respond_info("Filament force: confirm nozzle clearance before diagnosis")}

# 浮空诊断确认高阻力后提示并保持暂停
[gcode_macro FILAMENT_FORCE_CONFIRMED_JAM_ACTION]
gcode:
    {action_respond_info("Filament force: high resistance confirmed in free air")}
```

- `FILAMENT_FORCE_JAM_ACTION` 在故障暂停确认后调用，接收 `TOOL`、`FORCE_G`、`TARGET`、`FIRST_LAYER`、`SOURCE` 和 `E_SPEED`。配置自动诊断时，在经过验证的停车动作和 `M400` 完成，并确认浮空间隙后，由这个宏发出 `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`。
- `FILAMENT_FORCE_CONFIRMED_JAM_ACTION` 在二次诊断再次确认高阻力后调用。除上述字段外，还接收 `DIAG_MEAN_G`、`DIAG_PEAK_G` 和 `RESULT`。此时保持暂停，供检查或执行独立验证过的处置动作。

### 换刀与停靠辅助宏

这两个宏来自全功能示例，用于把机台自己的换刀或停靠动作包在抑制区间内。

```ini
# 换刀或停靠前暂时抑制检测
[gcode_macro FILAMENT_FORCE_SUPPRESS_BEGIN]
gcode:
    FILAMENT_FORCE_SUPPRESS ENABLE=1

# 换刀或停靠结束后恢复检测，并处理旧去皮
[gcode_macro FILAMENT_FORCE_SUPPRESS_END]
gcode:
    {% if 'TOOL' in params %}
        FILAMENT_FORCE_SET_TOOL TOOL={params.TOOL|int}
        FILAMENT_FORCE_SUPPRESS ENABLE=0
    {% else %}
        FILAMENT_FORCE_SUPPRESS ENABLE=0 REVALIDATE=1
    {% endif %}
```

停靠或拾取前调用 `FILAMENT_FORCE_SUPPRESS_BEGIN`。成功拾取后调用 `FILAMENT_FORCE_SUPPRESS_END TOOL=<工具号>`，空停靠结束时调用不带 `TOOL` 的 `FILAMENT_FORCE_SUPPRESS_END`。切换工具或要求复验时，随后要按热态去皮流程为当前工具重新取得有效参考。

## 命令参考

以下是插件直接注册的公开命令。语法中方括号表示可选参数，尖括号表示需要填写的值。示例按用途选用。

### 查看、调参和模型

| 命令 | 用途与参数 |
|---|---|
| `FILAMENT_FORCE_QUERY [TOOL=<n>]` | 查看布防状态、受力区间、模型保存和故障恢复状态。省略 `TOOL` 时查询当前工具。 |
| `FILAMENT_FORCE_SET [参数=值 ...]` | 临时调整监控、日志、检测或模型参数。重启后按 CFG 加载。恢复流程正在运行时拒绝调整。 |
| `FILAMENT_FORCE_RESET [TOOL=<n>]` | 清空指定工具的历史并请求持久化。省略 `TOOL` 时清空当前工具。重新学习前需取得有效去皮。待处理故障或诊断、恢复正在运行时拒绝。 |
| `FILAMENT_FORCE_SET_TOOL TOOL=<n>` | 绑定当前工具的独立历史，清理当前窗口并解除去皮锁定。用于实际换刀完成后。 |

```gcode
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
```

`FILAMENT_FORCE_SET` 支持下列参数。单位和范围与基础段里的对应配置相同。布尔参数用 `0` 或 `1`。

| 用途 | 可传参数 |
|---|---|
| 监控与日志 | `ENABLE`、`DEBUG_LOG`、`QUIET` |
| 堵头、断料及窗口 | `OH_SHIT_FORCE`、`MODEL_LEARNING`、`SIGMA_JAM`、`RUNOUT_DETECTION`、`HIGH_SIGMA`、`MIN_DELTA_G`、`CONFIRM_WINDOWS`、`RECOVER_WINDOWS`、`DROP_RATIO`、`RUNOUT_MAX_LEVEL_G`、`DETECTION_LENGTH`、`MIN_E_SPEED`、`IDLE_RESET_S`、`MIN_LEARN_S` |
| 模型 | `SPEED_BINS`、`HISTORY_N`、`MIN_LEARN_WINDOWS` |
| 主动耗材检查 | `PROBE_SPIKE_G`、`PROBE_RETRACT_MM`、`PROBE_EXTRA_PRIME_MM`、`PROBE_FEEDRATE` |

`ENABLE` 对应基础段的 `continuous_detection` 初始开关。修改采样或历史设置可能重建学习历史。调试日志中可查找 `filament_force ev=window`、`skip`、`model_validate` 和 `trip`。参考失效时先排查实际故障，再决定是否重新学习。

### 热态去皮与换刀抑制

| 命令 | 用途与参数 |
|---|---|
| `FILAMENT_FORCE_TARE CONFIRM=1 [CHECK=<0/1>]` | 在热态、浮空、卸载且运动排空时采样。`CHECK=1` 只测量参考力。默认 `CHECK=0`，要求已配置实测的 `tare_reference_g`，验证通过后锁定本次打印的去皮值。 |
| `FILAMENT_FORCE_SUPPRESS ENABLE=<0/1> [REVALIDATE=<0/1>]` | `ENABLE=1` 抑制检测，`ENABLE=0` 恢复检测。结束抑制时使用 `REVALIDATE=1` 解除旧去皮锁定，默认值为 `0`。 |

### 故障暂停、浮空诊断和恢复

| 命令 | 用途与参数 |
|---|---|
| `FILAMENT_FORCE_PAUSE` | 在打印中请求由插件管理的故障暂停，原因记录为 `manual`。 |
| `FILAMENT_FORCE_DIAG_READY CLEARANCE=1` | 仅在已暂停的诊断准备阶段接收。通常由 `FILAMENT_FORCE_JAM_ACTION` 在完成已验证的停车、运动排空和间隙确认后调用。 |
| `FILAMENT_FORCE_DIAGNOSE CLEARANCE=1 [RECOVER=<0/1>]` | 对已暂停的堵头执行一次配置的浮空挤出。默认 `RECOVER=0` 只诊断。`RECOVER=1` 请求在诊断通过且自动恢复已配置、各项检查通过时恢复。内部调度另用 `GENERATION` 匹配故障代次，手动调用时省略。 |
| `FILAMENT_FORCE_RESUME [VELOCITY=<mm/s>]` | 排除故障后恢复插件管理的暂停。可选速度传给恢复动作，普通暂停用原生 `RESUME`。 |
| `FILAMENT_FORCE_Z_ACK CONFIRM=1` | 打印机空闲且人工核对实际坐标后，确认待核对的 Z 账本。命令只清除已核对记录。 |

手动诊断时，先确认故障暂停、喷嘴浮空且温度与工具仍匹配，再执行 `FILAMENT_FORCE_DIAGNOSE CLEARANCE=1`。诊断结果及失败后的处置见[浮空诊断](DIAGNOSTIC.zh-CN.md)和[暂停与恢复](DIAGNOSTIC.zh-CN.md)。

### 主动检查、测试和标定

**这一组命令会驱动挤出机，断料测试还会加热。** 使用经过验证的实机条件并现场监督。

| 命令 | 用途与参数 |
|---|---|
| `FILAMENT_FORCE_CHECK_SPIKE [SPIKE_G=<gf>] [RETRACT=<mm>] [EXTRA_PRIME=<mm>] [FEEDRATE=<mm/s>]` | 回抽并复进，利用受力变化检查耗材是否存在。省略的参数取基础段对应值。结果可在后续宏读取 `last_probe_spike` 和 `last_probe_delta_g`。 |
| `FILAMENT_FORCE_TEST_RUNOUT RETRACT=<mm> TEMP=<°C> [SPEED=4.0] [RETRACT_SPEED=30.0]` | 监督断料测试。需要监控开启、传感器可用和有效热态去皮。等待目标温度后执行回抽和正向进给。两种速度均用 mm/s。空闲测试通过控制台报告。 |
| `FILAMENT_FORCE_CAL_OH_SHIT [MAX_TEMP=50] [EXTRUDE=8] [SPEED=2] [MARGIN=0.5] [APPLY=1]` | 冷挤出硬力标定。温度用 °C，距离用 mm，速度用 mm/s，`MARGIN` 范围为 `0 < 值 ≤ 1`。`APPLY=0` 仍执行测量运动，只返回建议。接受并应用的阈值由 `SAVE_CONFIG` 保存。 |

冷挤出标定适用于已确认安全载荷的机构，过程会临时允许冷挤出。阈值建议为测得峰值乘 `MARGIN`，峰值和建议值均高于现阈值时才接受。普通启用流程先验证称重标定、热态基准与已知安全力限；更详细的条件见[标定与误判处理](USER_GUIDE.zh-CN.md#高级标定与误判处理)。

### 相关 Klipper 命令

| 命令 | 在本插件中的用途 |
|---|---|
| `FILAMENT_FORCE_PREFLIGHT` | 在加热等待前检查新采样；仅在总层数缺失时尝试读取 OrcaSlicer 文件头。 |
| `SET_PRINT_STATS_INFO CURRENT_LAYER=<n>` | 由切片器在换层时上报当前层号，保持第 1 层从 `1` 开始。层号参与在线 Z 补偿、模型学习和自动恢复。 |
| `M400` | 等待当前排队运动完成。确认浮空间隙前需要等待对应停车动作完成。 |
| `PAUSE` / `RESUME [VELOCITY=<mm/s>]` | 普通暂停沿用现有宏。有待复查故障时，`RESUME` 先执行插件检查，并把可选的 `VELOCITY` 传给恢复动作。该动作可调用 `RESUME` 执行原有恢复宏。界面按钮应绑定 `RESUME`，直接调用改名后的底层命令会绕过检查。 |
| `SAVE_CONFIG` | 保存已应用的配置变更。硬力标定产生的阈值可由它写入 `printer.cfg`。 |

相关语法见 [Klipper G-Code 命令参考](https://www.klipper3d.org/G-Codes.html)。

## 旧配置迁移

旧段的位置、参数改名和退役项见[版本归档中的旧配置对照](../CHANGELOG.md#旧配置迁移)。
