# 首次堵头检测算法与配置

简体中文 | [English](JAM_DETECTION.md) · [首页](../README.zh-CN.md)

> 源码基准：main 8a13bc04。本文描述已实现行为，不是未来方案。图与受力数值示例均为合成示意；默认参数不等于设备安全推荐值。

## 1. 算法分类及范围

首次堵头检测有两种核心算法：绝对力超限持续判定、自适应挤出力模型统计 HIGH 判定。满足各自门控时并行运行。恢复模型校验是完整性门控及保守故障路径，不是第三个独立首次堵头检测器。LOW/断料、传感器健康保护、浮空诊断及恢复验证各有独立职责。

```mermaid
flowchart TD
 A["标定受力采样 F(t)"] --> Q["采样有效性 / 布防 / 基准锁定"]
 Q --> H["原始受力绝对基准差"]
 H --> D{"超过绝对阈值且持续时间满足？"}
 Q --> R["尾随滑动均值：50 ms"]
 R --> W["非重叠正向 E 窗：7 mm"]
 E["E 轴指令位移"] --> W
 W --> B["合格窗口：受力特征与速度组"]
 B --> M["滚动模型：最近 16 个接纳值；5 个成熟"]
 M --> S{"连续 3 个有效 HIGH 窗？"}
 D -->|是| J["疑似堵头：故障暂停"]
 S -->|是| J
 S -->|否| W
 J --> F["可选浮空诊断 / 人工检查"]
```

## 2. 绝对力超限检测

设 F(t) 为标定后的有符号受力，F0 为锁定的静止基准。硬力路径使用未经过滑动均值滤波的绝对基准差，不依赖模型成熟度：

$$A(t)=|F(t)-F_0|,\qquad A(t)\ge F_{\max}$$

首个合格超限样本启动计时，后续合格样本持续达到或超过阈值，MCU 样本时间差达到 jam_dwell_s 后触发。低于阈值、资格不满足或采样间隔超限时清零。它是持续超限计时，不是滑动平均或峰值计数。需监控布防、基准锁定、曾出现有效正向 E 且无待处理故障；抑制及特殊流程有门控。曾出现正向 E 后并非每个采样时刻都要求当前 E 速度为正。主机请求暂停，并非 MCU/驱动硬件急停。

| 参数 | 默认 | 作用 |
|---|---|---|
| oh_shit_force | 4000 g | 绝对力阈值；须实机验证 |
| jam_dwell_s | 0.15 s | 持续超限时间 |
| window_max_sample_gap_s | 0.05 s | 采样缺口中断计时 |

没有独立硬力开关。continuous_detection 控制整个监测；sigma_jam 只控制统计 HIGH 确认。若 oh_shit_force 已由 SAVE_CONFIG 保存，不要在 include 文件中重复定义。

## 3. 自适应统计堵头检测

### 3.1 区分三类窗口与确认计数

| 结构 | 默认 | 推进依据 | 用途 |
|---|---|---|---|
| 滑动时间滤波窗 | 0.05 s | 每个传入的合格受力样本 | 信号平滑 |
| 正向 E 距离检测窗 | 7 mm | 累计耗材正向指令进给 | 每个完成窗产生一个受力特征及评分 |
| 模型滚动历史窗 | 16 个接纳值 | 对应速度组的新接纳窗 | 更新均值及标准差 |
| 连续异常确认计数 | 3 | 有效 HIGH 评分 | 触发疑似堵头 |

现有实现并不是固定时长滑动堵头判定窗。没有统计最近 60 s 回弹次数、也没有用固定一分钟均值对比模型的规则。confirm_max_gap_s（30 s）仅用于相邻有效观测之间的证据过期，不是总回看窗口长度。

![三类窗口对比示意](media/jam-windows.zh-CN.svg)

### 3.2 滑动时间滤波

$$R_i=\frac{1}{n_i}\sum_{t_i-T_r\le t_j\le t_i}F_j,\qquad T_r=0.05\,\mathrm{s}$$

滑动均值在活动 E 窗口内随有效样本时间戳推进。E 窗清零时滤波样本队列也清空，不跨窗口连续滤波。假设均匀 660 SPS，50 ms 约含 33 个样本，实际取决于时间戳及窗起点。该滤波只平滑受力，不直接判断堵头。

### 3.3 基于进给距离的受力特征

$$S_k=\sum_{j\in k}\Delta E_j^+\ge L_E,\qquad L_E=7\,\mathrm{mm}$$

$$x_k=\frac{1}{N_k}\sum_{i\in k}|R_i-F_0|,\qquad \bar v_k=\frac{\sum_{j\in k}v_j\Delta E_j^+}{\sum_{j\in k}\Delta E_j^+}$$

E 指耗材指令位移，不是 XY 路径长度或真实熔体流量。主机默认 250 ms 轮询 E；有效累计达到 7 mm 即输出一个特征并重置累计器，超出目标的余量不保留。相邻完成窗非重叠，不是滑动 7 mm 窗。排除回抽及等量复进，长空闲清除未完成窗；空闲后首窗短于 min_learn_s 时同时跳过学习及评分，连续挤出不单因时长短而跳过。样本数量、间隔、覆盖须合格；空窗不评分。

### 3.4 挤出力模型

每工具按距离加权 E 速度硬分组，边界为 1、2、4、7 mm/s。每组以有限 FIFO 保存接纳的窗口特征，默认容量 16、5 个即按数量成熟；相邻组不插值。这是受力与 E 速度的统计映射，不是温度/流量/压力解析模型。使用总体标准差。

$$\mu_b=\frac1m\sum_{j=1}^{m}x_j,\qquad \sigma_b=\sqrt{\frac1m\sum_{j=1}^{m}(x_j-\mu_b)^2}$$

更新前以成熟速度组及全局断料参考交叉门控。成熟后只接纳正常且不低于对应均值 90% 的窗口。HIGH 采用更新后的速度组参考（包含本次刚成熟的组），随后进行全局 LOW。初次学习依赖有效、人工监督的正常数据及适用交叉门控；5 个窗口不代表统计收敛。未实现独立加速度、转角、层数或回弹特征。

### 3.5 HIGH 评分与连续确认

$$\sigma_{\mathrm{eff}}=\max(\sigma_b,\delta,0.08|\mu_b|)$$

$$H_b=\mu_b+\max(k\sigma_{\mathrm{eff}},0.5\delta),\qquad z=\frac{x_k-\mu_b}{\sigma_{\mathrm{eff}}}$$

HIGH 要求 x_k 严格大于 H_b（等于不触发 HIGH）。k 为 high_sigma（4），δ 为 min_delta_g（15 g）。示例：均值 500 g、总体标准差 20 g，则有效标准差 40 g、高力阈值 660 g。为固定参考合成示意；实际参考会更新。

![合成统计阈值](media/force-bands.zh-CN.svg)

HIGH 累加工具级连续异常计数，可跨已学习速度组。一次有效非 HIGH 立即清零异常计数；recover_windows 表示达到相应健康次数后清除 suspect 标志。短窗或未成熟 HIGH 跳过时保留计数，既不累加也不证明健康。相邻有效观测间隔超过 30 s、时间倒退或窗口质量判为无效时清除证据。默认 3 次 HIGH 触发；没有 N-of-M 投票或固定总时间范围。全局 LOW 可独立触发断料。

### 3.6 理论检测时延

$$T_w\approx L_E/\bar v_E,\qquad T_{\mathrm{confirm}}\approx N_c L_E/\bar v_E$$

| E 速度 (mm/s) | 单窗 (s) | 三窗 (s) |
|---:|---:|---:|
| 0.5 | 14 | 42 |
| 1 | 7 | 21 |
| 2 | 3.5 | 10.5 |
| 4 | 1.75 | 5.25 |
| 7 | 1 | 3 |

假设 E 连续匀速、模型可信、窗口均有效且异常从窗口起点开始。实际时延受部分窗口、轮询、采样、跳过、运动中断及调度影响，不是保证的响应期限。42 s 一行与 30 s 单间隔上限不矛盾，每个理想相邻窗口间隔仅 14 s。

## 4. 配置参数映射

所有参数均归入现有 [filament_force]；以下仅为逻辑分组，并非支持独立 CFG 配置段。值为源码默认，不是整机替换配置。

```ini
# 公共监控与信号门控
continuous_detection: True
sensor: load_cell_probe
extruder: extruder
baseline_time: 0.15
baseline_max_span_g: 100.0
baseline_timeout_s: 3.0
sensor_timeout_s: 2.0
sample_max_age_s: 1.0
window_max_sample_gap_s: 0.05
window_min_samples: 5

# 绝对力
#oh_shit_force: 4000.0  # 实测安全值；避免重复 SAVE_CONFIG
jam_dwell_s: 0.15

# 统计特征
rolling_window: 0.05
detection_length: 7.0
min_e_speed: 0.5
poll_interval_ms: 250
idle_reset_s: 0.3
min_learn_s: 1.5

# 统计模型
speed_bins: 1.0, 2.0, 4.0, 7.0
history_n: 16
min_learn_windows: 5
model_persistence: True
model_profile: default
model_save_interval: 60.0

# 统计评分及确认
sigma_jam: True
high_sigma: 4.0
min_delta_g: 15.0
confirm_windows: 3
confirm_max_gap_s: 30.0
recover_windows: 2

# 全局 LOW（断料及学习门控）
drop_ratio: 0.35
runout_max_level_g: 80.0

# 日志
debug_log: False
quiet: False
```

尤其 rolling_window 控制滤波、detection_length 控制评分距离、history_n 控制模型记忆容量、confirm_windows 控制确认次数，均不是固定时长堵头判定窗。调试用 FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0 和 FILAMENT_FORCE_QUERY。查看 raw_g（窗口特征而非 ADC 原始值）、mean_g、stdev_g、z、kind、streak、learned、skip；trip 日志记录来源/原因。SET 不持久修改 CFG。部分采样/模型参数修改会重建历史；传感器安装或标定变化后用新 model_profile。不要仅为消除误报放宽安全阈值。

## 5. 其他故障路径与边界

恢复模型：相关历史参考使用 max(3σ, δ, 0.15μ) 容差及分类门控校验，三个匹配窗通过；持续不匹配达到 confirm_windows 可保守暂停，即使 sigma_jam 关闭。相关参考待校验期间冻结学习。适配器在此阶段将触发标为 model_validation，包括普通统计触发；这是来源标记，不证明存在独立检测算法。浮空诊断在暂停后可选执行，正常浮空力不证明真实出料。传感器看门狗与 Z/恢复所有权是独立保护路径。现有版本没有最近一分钟回弹计数检测器。

源码定位: [signal_core.py](../src/filament_force/signal_core.py) · [protection_controller.py](../src/filament_force/protection_controller.py) · [protection.py](../src/filament_force/protection.py) · [force_model.py](../src/filament_force/force_model.py) · [band_detection.py](../src/filament_force/band_detection.py) · [detection_pipeline.py](../src/filament_force/detection_pipeline.py) · [confirmation.py](../src/filament_force/confirmation.py) · [filament_force.py](../src/filament_force/filament_force.py).

[完整配置](CONFIGURATION.zh-CN.md) · [诊断恢复](diagnostic-recovery.zh-CN.md) · [验证报告](H_VALIDATION.md)
