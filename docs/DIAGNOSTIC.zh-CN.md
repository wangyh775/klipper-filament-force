# 浮空二次诊断

简体中文 | [English](DIAGNOSTIC.md) · [首页](../README.zh-CN.md) · [系统架构](ARCHITECTURE.zh-CN.md)

> 当前 v0.2 实现；配图均为示意，实机验收仍待完成。

## 目的与准备

诊断在模块故障暂停确认后进行。绝对力、统计 HIGH、持续恢复模型失配共用 JAM 流程。它不是首次检测器。必须明确安全浮空，默认准备宏不移动、不授权。

![图 5. 两种堵头来源共享诊断入口。](media/zh-CN/05-strategies.svg)

*图 5. 两种堵头来源共享诊断入口。*
核心先暂停，再执行弱定义准备宏 `FILAMENT_FORCE_JAM_ACTION`，参数 TOOL、SOURCE、FORCE_G、E_SPEED、TARGET、FIRST_LAYER。设备安全停靠且 M400 后才可执行 `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`。默认不授权。`FILAMENT_FORCE_CONFIRMED_JAM_ACTION` 处理重复浮空高阻力，默认保持暂停并提示；新增 DIAG_MEAN_G、DIAG_PEAK_G、RESULT。断料独立处理。

![图 6. 物理解释，不是出料确证。](media/zh-CN/06-free-air.svg)

*图 6. 物理解释，不是出料确证。*
![图 7. 名义脉冲时序，非实测。](media/zh-CN/07-pulses.svg)

*图 7. 名义脉冲时序，非实测。*
默认速度 3 mm/s，可选匹配模式以配置速度为上限。实际 E 长度 max(配置最小长度, v×0.5 s)，默认 1.5 mm×3。空闲 0.8 s 取中位数，至少五个样本，默认最大跨度 30 gf。名义运动中段 60% 统计基准相对绝对力，检查覆盖。峰值上限 min(diagnostic_force_limit, oh_shit_force)，阻止后续脉冲，默认请求主机停机，但不能保证立即取消队列中运动。全部高力→restriction_suspected；全部低力→low_force；全部在范围内→flow_compatible；混合/缺失/范围无效→inconclusive；超限→force_limit。优先诊断速度组模型，人工备用范围不能授权自动恢复。诊断速度不低于触发速度时可跨可信组；较低速度需同组且 ≥80% 触发速度。不独立学习浮空模型。正常受力不证明出料；跨组假设须实机验证。

## 脉冲测量与参考

第 j 个脉冲均值 m_j = 名义区间中间 60% 样本的 |Fᵢ−F_idle| 平均值；峰值 p_j 为捕获脉冲样本的最大绝对偏差。可用学习参考要求 μ、σ 有限，μ > min_delta_g > 0、σ ≥ 0、high_sigma > 0。诊断下界为 max(min_delta_g, L_low)，须满足 0 < 下界 < H < 安全上限，不截断 H。不满足时人工范围可分类，但不能授权自动恢复。短脉冲与打印滑动窗口统计量不等价，跨组使用是待实机验证的工程假设。基准 0.8 s，名义脉冲至少 0.5 s，每次 M400 后等待 0.3 s；实际运动由规划器决定。


设诊断速度为 $v_d$、配置最小脉冲长度为 $l_{\min}$，名义脉冲区间为 $[a_j,b_j]$，其中段样本集合为 $\mathcal I_j$：

$l_d=\max(l_{\min},0.5v_d),\qquad T_p=l_d/v_d$

$m_j=\frac1{|\mathcal I_j|}\sum_{i\in\mathcal I_j}|F_i-F_{\mathrm{idle}}|,\qquad p_j=\max_{\mathrm{captured}}|F_i-F_{\mathrm{idle}}|$

$F_{\mathrm{cap}}=\min(\text{diagnostic\_force\_limit},F_{\max}),\qquad L_d=\max(\delta,D),\quad U_d=H$

其中 $D$、$H$ 分别为参考模型 LOW 和 HIGH 阈值（见[断料](RUNOUT_DETECTION.zh-CN.md)与[堵头检测](JAM_DETECTION.zh-CN.md)）。模型范围要求 $0<L_d<U_d<F_{\mathrm{cap}}$。全部均值严格大于 $U_d$ 为高阻力、严格小于 $L_d$ 为低力、均处于闭区间 $[L_d,U_d]$ 为受力兼容；混合结果不确定。峰值安全上限优先。诊断还要求同工具、允许挤出，实际与目标温度分别距原正目标不超过 10 ℃。

## 配置与操作

```ini
# 归入 [filament_force]；源码默认值，非设备安全值
diagnostic_enabled: False
diagnostic_auto: False
diagnostic_match_speed: False
diagnostic_speed: 3.0
diagnostic_pulse_mm: 0.5
diagnostic_pulses: 3
diagnostic_baseline_span: 30.0
diagnostic_max_sample_gap_s: 0.05
diagnostic_force_limit: 0
diagnostic_force_min: 0
diagnostic_force_max: 0
diagnostic_shutdown_on_limit: True
```

验证正的安全力上限、温度及运动后才启用。故障暂停确认并安全停靠后，人工使用 `FILAMENT_FORCE_DIAGNOSE CLEARANCE=1`，默认不请求恢复。自动诊断需 diagnostic_auto，且准备宏在 M400 后明确执行 `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`。每次故障一次诊断，新重试另计。名义脉冲完整覆盖、有限且递增时间戳、相邻及端点间隔合格才有效，仅中段正常不够。峰值超限优先于其他分类；人工范围能分类但不能授权自动恢复。

| 结果 | 含义与响应 |
|---|---|
| restriction_suspected | 所有均值高，调用确认高阻力宏，保持暂停 |
| flow_compatible | 全部在范围内，仅进入恢复资格检查 |
| low_force | 全部低于下限，保持暂停 |
| inconclusive | 混合、缺样或参考不可用，保持暂停 |
| force_limit | 安全上限，停止后续脉冲，默认请求主机停机 |

高力不是喷嘴堵塞的唯一证据；正常力不证明出料。不独立学习浮空模型，不检测机械回弹，不自动调整 PA。

[恢复](RECOVERY.zh-CN.md) · [配置](CONFIGURATION.zh-CN.md) · [首次检测](JAM_DETECTION.zh-CN.md)
