# 完整算法原理

简体中文 | [English](ALGORITHM.md) · [首页](../README.zh-CN.md) · [系统架构](ARCHITECTURE.zh-CN.md)

> 依据整合版 v0.2 运行源码（基准 main 8a13bc04）。公式、参数与状态转换描述当前实现；数值及配图是工程示意，不是实测验证。本文按完整运行链路组织，专项文档解释参数与各模块细节。

## 1. 算法总体设计

系统由连续检测与故障处理闭环构成。首次堵头有且只有两种核心检测算法：**绝对力超限持续检测**与**自适应统计 HIGH 检测**。统计 LOW 用于断料；恢复模型验证是可信度门控及保守故障路径；独立保护监测数据与执行安全；主动耗材存在检查、浮空二次诊断和恢复验证各有不同的运行阶段。

![完整运行流程](media/zh-CN/system-lifecycle.svg)

绝对力路径按有效受力采样推进，统计路径按正向 E 距离窗推进，独立保护按主机定时器推进。三条路径不等待彼此完成。暂停确认后可选诊断和恢复；恢复确认不等于恢复验证通过。正常打印和自动恢复验证使用不同的学习规则。

## 2. 输入、工况与受力基准

输入为标定受力 $F_i$、MCU 样本时间 $t_i$、主机单调时间 $u_j$、挤出机历史指令位置 $E_j$、工具和打印状态。源码中的 g 单位是标定质量等效的克力（gf），不是原始 ADC 计数；E 是耗材指令位移而非 XY 路径长度或实际熔体流量。

样本须有限、时间严格递增；可获得 MCU 估计打印时间时，要求估计时间减样本时间位于 $[-0.1,\text{sample\_max\_age\_s}]$ s，默认最大年龄 1 s。主机到达时间用于断流判断，不与 MCU 时钟直接相减。

正常监测基准来自布防后、有效正向 E 出现前已确认的空闲采样。默认至少 5 点，持续 0.15 s、极差不超过 100 gf，相邻样本间隔不超过 0.1 s：

$$F_0=\frac{1}{n_0}\sum_{i=1}^{n_0}F_i,\qquad \max(F_i)-\min(F_i)\le B_0$$

符合条件后锁定 $F_0$，不在打印途中用载荷重新去皮。基准不可用时不伪造零参考；有效进给后等待基准超时（默认 3 s）进入保护。重新布防、换刀等场景按生命周期清理基准；自动恢复可使用已重新验证的基准。

## 3. 原始力路径：绝对力超限检测

$$A_i=|F_i-F_0|,\qquad A_i\ge F_{\max}$$

满足监测门控、基准锁定、曾有有效正向 E、无待处理故障时，连续合格样本超限开始计时。设首个超限时间为 $t_a$，当 $t_i-t_a\ge T_d$ 时触发 JAM。低于阈值、失去资格或采样间隔超限会中断计时。默认 $F_{\max}=4000$ gf，$T_d=0.15$ s，间隔上限 0.05 s；阈值必须按传感器、送料器和热端承载能力验证。

这条路径不使用滑动滤波、不等待 E 距离窗、不需要学习模型；曾有正向 E 后不要求每个样本时刻都在进给。特殊标定、主动检查、抑制及诊断等流程按自身门控运行。统计 HIGH 开关不关闭绝对力路径。绝对力触发源为 hard，本地动作仍是主机调度的暂停而非硬件实时急停。

## 4. 统计路径：有效挤出与特征提取

### 4.1 有效进给

默认每 250 ms 轮询历史 E 指令位置，令 $\Delta E_j=E_j-E_{j-1}$、$\Delta u_j=\max(u_j-u_{j-1},10^{-6})$。令 $q$ 为尚未补回的回抽距离，则

$$
(\Delta E_j^+,q_j)=
\begin{cases}
(0,q_{j-1}-\Delta E_j), & \Delta E_j<0\\
(\max(0,\Delta E_j-q_{j-1}),\max(0,q_{j-1}-\Delta E_j)), & \Delta E_j\ge0
\end{cases}
$$

回抽清除未完成窗；等量复进不参与统计。有效速度 $v_j=\Delta E_j^+/\Delta u_j$ 低于 0.5 mm/s 时视作空闲；空闲超过 0.3 s 清除部分窗口。空闲后的首个完成窗若测得窗时长低于 1.5 s 则跳过统计学习和评分；连续进给的窗口不会仅因短于该时长而跳过。

### 4.2 三类窗口

![滑动滤波、进给距离窗和模型历史](media/jam-windows.zh-CN.svg)

在活动 E 窗内，对合格受力做尾随时间均值：

$$R_i=\frac{1}{n_i}\sum_{t_i-T_r\le t_j\le t_i}F_j,\qquad T_r=0.05\ \mathrm{s}$$

滤波队列随 E 窗清理。累计有效进给达到 $L_E=7$ mm 时输出特征：

$$S_k=\sum_{j\in k}\Delta E_j^+\ge L_E$$

$$x_k=\frac{1}{N_k}\sum_{i\in k}|R_i-F_0|,\qquad \bar v_k=\frac{\sum_{j\in k}v_j\Delta E_j^+}{\sum_{j\in k}\Delta E_j^+}$$

相邻 E 窗不重叠，超出 7 mm 的余量不传给下一窗。速度是距离加权的 E 指令速度。窗口起始/结束由轮询驱动，不是严格同步的熔体流量测量。

窗口质量要求：$N_k\ge5$、样本最大间隔不超过 0.05 s，且样本覆盖跨度加轮询周期和最大样本年龄不短于测得 E 窗时长。无效窗清除异常、恢复及模型验证证据，连续无效达到确认数触发保护；无样本窗不输出特征。短段和无效窗不是健康证据。

| 结构 | 默认 | 用途 |
|---|---|---|
| 滑动时间窗 | 50 ms | 每个受力样本平滑 |
| 正向 E 距离窗 | 7 mm | 产生一个特征和速度 |
| 模型历史 FIFO | 16 个准入特征 | 滚动学习统计量 |
| 连续异常确认 | 3 次 | 判定触发；不是固定时间窗 |

## 5. 自适应挤出力模型

对每个工具分别建模。按 $\bar v_k$ 硬分组，默认边界 1、2、4、7 mm/s，形成五组；不跨组插值。每组保存最多 16 个准入特征，达到 5 个按数量成熟。另有每工具的全局历史，用于断料 LOW，不作为跨速度通用堵头上限。

![速度分组与统计参考](media/zh-CN/04-bins.svg)

对于任一历史 $\mathcal H=(x_1,\ldots,x_m)$，

$$\mu=\frac1m\sum_{j=1}^{m}x_j,\qquad \sigma=\sqrt{\frac1m\sum_{j=1}^{m}(x_j-\mu)^2}$$

采用总体标准差。历史是统计映射，不是熔体本构模型；数量成熟不等同于统计收敛或训练数据已证实健康。

**学习准入与执行顺序：** 先以更新前成熟速度组及全局参考交叉评分。成熟速度组必须为 NONE，成熟全局参考不得为 LOW，否则冻结双方学习。各成熟历史只有自身分类为 NONE 且 $x_k\ge0.9\mu$ 时才接纳；未成熟历史按门控接纳。之后更新速度组，使用更新后的速度组进行 HIGH 确认，再以全局更新前统计量执行 LOW 确认与全局学习。新成熟速度组可在本窗评分；全局历史在未成熟分支学习时不直接触发 LOW。

**重启校验：** 模型按 profile 与配置指纹持久化。恢复成熟历史后相关参考待验证，采用容差

$$\varepsilon=\max(3\sigma,\delta,0.15\mu)$$

速度组要求 NONE 且 $|x_k-\mu|\le\varepsilon$。全局参考优先使用成熟速度组一致性，否则使用自身容差，并要求非 LOW。相关参考待验证时冻结学习；全部相关匹配且无触发的连续三个观测使相应参考通过，持续失配达到确认数可保守触发 JAM，普通 HIGH/LOW 触发优先。标记 model_validation 的故障不能自动恢复，即使统计 HIGH 关闭，保守失配保护仍可触发。

模型以分离快照及原子 JSON 保存；未成熟、缺失或不兼容参考按实际恢复规则重新学习。材料、热端温度、喷嘴、PA、传感器安装或标定变化需重新选择和验证 profile；禁止用 RESET 掩盖待处理故障。详见[模型专题](FORCE_MODEL.zh-CN.md)。

## 6. 统计 HIGH 与 LOW 判据

对指定参考：

$$\sigma_{\mathrm{eff}}=\max(\sigma,\delta,0.08|\mu|),\qquad H=\mu+\max(k_\sigma\sigma_{\mathrm{eff}},0.5\delta)$$

$$D=\min(r\mu,D_{\max}),\qquad z=\frac{x_k-\mu}{\sigma_{\mathrm{eff}}}$$

其中默认 $k_\sigma=4$、$\delta=15$ gf、$r=0.35$、$D_{\max}=80$ gf。均值低于 $\delta$ 时禁用 LOW。实际通用评分先检查 LOW，再检查 HIGH：

$$
c(x_k)=
\begin{cases}
\mathrm{LOW}, & \mu\ge\delta\ \land\ x_k\le D\\
\mathrm{HIGH}, & x_k>H\\
\mathrm{NONE}, & \text{otherwise}
\end{cases}
$$

![统计上下界示意](media/force-bands.zh-CN.svg)

速度组 HIGH 是堵头证据，全局 LOW 是断料证据。二者使用同一特征但不同参考、确认状态和输出。速度组 LOW 不直接触发断料；全局 HIGH 不直接触发堵头。二者仍可参与学习准入。

每工具维护独立连续 HIGH、LOW 确认计数。对相应有效评分，异常则计数加一，非目标异常则清零；默认达到 3 次触发。两个健康评分可清除 suspect 标记，但第一个有效非目标异常已清除相应异常计数。短段跳过不推进计数；未成熟 HIGH 不评分、不清除已有 HIGH 证据。相邻合格统计观测间隔超过 30 s 或时间倒退清除证据，窗口质量无效也清除证据。30 s 是相邻观测间隔，不是总回看窗。若同一观测两种触发均成立，普通统计协调器优先 HIGH；恢复模型失配仅在没有普通触发时补充保守 JAM。

连续匀速、全窗异常、参考成熟且窗口有效的理想统计确认时间为

$$T_{\mathrm{confirm}}\approx N_c\frac{L_E}{v_E}$$

| E 指令速度 (mm/s) | 三窗理想时间 (s) |
|---:|---:|
| 0.5 | 42 |
| 1 | 21 |
| 2 | 10.5 |
| 4 | 5.25 |
| 7 | 3 |

真实响应还受当前部分窗、轮询、瞬态跳过、采样和调度影响，不是保证时延。当前没有最近一分钟回弹计数、固定总时长滑动堵头判定、加速度或温度补偿模型。

## 7. 独立保护、首次判定与动作

保护看门狗默认 250 ms 检查实际打印状态，独立于统计窗口：断流 2 s、有效进给后基准不可用 3 s、故障暂停绕过、未解决 Z 账本或连续无效窗等可发起保护暂停；暂停确认失败或请求超时按保护路径请求主机停机。已确认暂停及明确换刀抑制按实际生命周期门控。禁止将传感器故障当成普通堵头学习或自动恢复。

| 判定 | 后续动作 |
|---|---|
| hard / band HIGH | 记录上下文及可选受力窗口，独立故障暂停、确认后执行堵头准备 |
| model_validation | 保守故障暂停，可选诊断但不可自动恢复 |
| 全局 LOW | 独立断料模板及故障暂停，人工排故 |
| 保护故障 | 独立保护暂停，必要时停机 |
| 未触发 | 继续监测；仅允许准入的窗口更新历史 |

故障处理、事件通知解耦。事件尽力投递，不作为暂停、诊断或恢复授权。人工模块暂停不会伪造 JAM，普通原生暂停不抢占模块所有权。

主动耗材检查属于显式命令，非连续检测。若回抽后力 $F_1$、复进过程中峰值 $F_p$、最终力 $F_2$，判据为

$$\max(|F_p-F_1|,|F_2-F_1|)\ge F_{\mathrm{spike}}$$

默认 50 gf；它只提供耗材存在启发式，不直接触发连续断料。主动运动需安全工况。

## 8. 浮空二次诊断算法

首次 JAM 暂停并确认后执行准备动作。默认不自动移动或授权。诊断须显式启用、已安全浮空、同一工具、正的标定力上限、允许挤出，且实际温度与目标温度分别距原正目标不超过 10 ℃。人工诊断默认不申请恢复；自动诊断需明确授权。每次故障只允许一次诊断，新重试另计。

![浮空诊断物理解释](media/zh-CN/06-free-air.svg)

设速度 $v_d$、配置最小脉冲长度 $l_{\min}$，则

$$l_d=\max(l_{\min},0.5v_d),\qquad T_p=l_d/v_d$$

默认 3 mm/s、最小长度 0.5 mm、3 个脉冲，实际每个 1.5 mm，名义时长 0.5 s。可选匹配速度模式受配置上限限制。静止 0.8 s 采样取中位数为诊断基准 $F_{\mathrm{idle}}$；默认极差 30 gf，完整覆盖及采样间隔须符合诊断要求。

![诊断脉冲时序](media/zh-CN/07-pulses.svg)

第 $j$ 个脉冲的名义区间 $[a_j,b_j]$，仅取中间 60% 的合格样本集合 $\mathcal I_j$ 计算均值；所有捕获样本用于峰值安全检查：

$$m_j=\frac1{|\mathcal I_j|}\sum_{i\in\mathcal I_j}|F_i-F_{\mathrm{idle}}|,\qquad p_j=\max_{\mathrm{captured}}|F_i-F_{\mathrm{idle}}|$$

中段合格不足以代替全名义脉冲覆盖，完整区间与中段均需至少 5 点、有限递增时间戳及相邻/边缘间隔合格，默认 0.05 s；中段还须覆盖首尾各四分之一区域。实际运动由固件规划决定。

安全上限 $F_{\mathrm{cap}}=\min(\text{diagnostic\_force\_limit},F_{\max})>0$。已建立诊断基准后的捕获峰值达到上限优先于分类，停止后续脉冲，默认请求主机停机。

诊断参考优先使用诊断速度组的成熟可用参考，要求 $\mu>\delta>0,\sigma\ge0,k_\sigma>0$ 且有限。定义 $L_d=\max(\delta,D)$、$U_d=H$，要求 $0<L_d<U_d<F_{\mathrm{cap}}$；不能把 HIGH 上界截断为安全上限充当正常参考。不可用时人工范围只允许分类，不授权自动恢复。

| 诊断结果（按优先级） | 判据 | 动作 |
|---|---|---|
| force_limit | 捕获超限 | 停止脉冲，默认停机请求 |
| inconclusive | 脉冲数不足、范围无效或覆盖失败 | 保持暂停 |
| restriction_suspected | 全部 $m_j>U_d$ | 确认高阻力动作，保持暂停 |
| low_force | 全部 $m_j<L_d$ | 保持暂停 |
| flow_compatible | 全部 $L_d\le m_j\le U_d$ | 等待恢复资格检查 |
| inconclusive | 其他混合结果 | 保持暂停 |

兼容结果不是出料确证。只有模型范围且诊断/故障参考可信、触发速度为正、速度兼容时才具备匹配资格：诊断速度不低于触发速度可跨可信组；较低速度须同组且至少为触发速度的 80%。诊断短脉冲和打印距离窗统计量不完全等价，这一工程假设仍需实机验证。诊断不独立学习新模型。

## 9. 恢复决策与首层补偿

自动恢复须请求并启用、诊断兼容且匹配、故障来源可恢复（hard 或 band；验证期间再次 hard 不可自动恢复）、已确认模块暂停、同工具和温度、明确层数、可信参考、合格恢复宏及预算。模型失配、保护故障、断料及未知层不自动恢复。

非首层采用普通恢复策略，不调整 Z，默认连续普通尝试上限 2 次。首层必须显式确认 layer=1、原始已归零且 Z 高度在 0–0.60 mm 内、启用补偿、所有诊断脉冲均值不高于默认 2000 gf，并满足时间间隔、次数和坐标安全条件。首层补偿关闭则保持暂停，不降级为普通恢复。

$$\Delta Z=s_z=0.02\ \mathrm{mm},\qquad Z_{\mathrm{sum}}+\Delta Z\le Z_{\max}=0.06\ \mathrm{mm}$$

默认最多 3 次、间隔至少 10 s；正向必须实机验证为增加物理间隙。固定步长不是由力与间隙拟合的闭环增益。恢复准备后排空运动队列，重新采集 0.8 s 静止基准（预留 0.25 s 到达时间），要求上下文与位置不变、无超限及漂移不超过基准跨度限制。首层将补偿暂存在兼容暂停状态的基准、归零及最后位置的 Z 项，保持逻辑坐标意义；先写持久化账本，再修改保存状态，核对恢复后实际原点才提交。无法确认时拒绝自动恢复或锁存等待人工核对。所有自动尝试在准备前计数，单任务累计默认不超过 10 次，含首层。

![首层有限补偿示意](media/zh-CN/08-z-feedback.svg)

## 10. 恢复后验证与重试

自动恢复确认后进入专用恢复验证。冻结学习，继续有效 E 窗与可信速度组评分，并用成熟全局 LOW 覆盖低力判定。参考缺失或待验证、无效窗清除证据；短段跳过。正常评分累加健康计数并清除异常；异常评分（HIGH 或 LOW）累加异常并清除健康计数。间隔不为正或超过 30 s 清除证据。首层连续 2 个 NONE、普通连续 3 个 NONE 通过；独立超时默认 60 s，即使没有完成窗口也终止验证。绝对力路径及看门狗仍生效。

异常计数达到确认数（默认 3）时，只有当前 HIGH 且仍有预算才可能重试。首层还要求同速度组、速度偏差不超过触发速度 20%、前次归一化异常 $z_{\mathrm{before}}>0$ 且

$$z_{\mathrm{after}}\le (1-\eta)z_{\mathrm{before}},\qquad \eta=0.15$$

才可返回新的故障暂停及浮空诊断入口。初次 hard 来源没有可用于该比较的 before_z，不能据此自动重复首层补偿。LOW、改善不足、预算不足或超时保持/重新暂停；验证期间硬超限可进入故障诊断但不可再自动恢复。持续健康默认达到 60 s 且至少 3 个合格健康窗口后只重置连续预算，不清除单任务累计或 Z 预算。

人工排故后通过模块恢复接口，要求模块拥有的确认暂停；保护故障需新鲜样本，未解决 Z 事务禁止恢复。人工恢复确认后直接返回监督监测，不进入自动专用验证，也不重置自动预算。普通 PAUSE/RESUME 保持独立。停机、取消和任务结束退出当前任务；坐标账本跨进程保留以保护安全，不表示支持跨重启续打。

![故障生命周期状态机](media/zh-CN/09-fsm.svg)

## 11. 配置映射与适用边界

| 逻辑组 | 主要配置 |
|---|---|
| 采样与基准 | sensor、sample_max_age_s、baseline_time、baseline_max_span_g、baseline_timeout_s、sensor_timeout_s |
| 特征构建 | rolling_window、detection_length、poll_interval_ms、min_e_speed、idle_reset_s、min_learn_s、window_min_samples、window_max_sample_gap_s |
| 学习与判定 | speed_bins、history_n、min_learn_windows、model_profile、model_persistence、high_sigma、min_delta_g、drop_ratio、runout_max_level_g、confirm_windows、confirm_max_gap_s |
| 绝对力 | oh_shit_force、jam_dwell_s、continuous_detection、sigma_jam（仅统计 HIGH 开关） |
| 二次诊断 | diagnostic_enabled、diagnostic_auto、diagnostic_speed、diagnostic_pulse_mm、diagnostic_pulses、diagnostic_force_limit 及参考/质量配置 |
| 恢复及保护 | auto_resume_enabled、auto_resume_max_attempts、auto_resume_job_max_attempts、recovery_verify_timeout、first_layer_z_enabled 及 Z/验证参数 |

所有选项仍属于同一 [filament_force]；逻辑分组不是独立 CFG 节。完整默认值及约束以[配置手册](CONFIGURATION.zh-CN.md)为准。通过[用户手册](USER_GUIDE.zh-CN.md)的查询和日志检查参考、窗口、异常及恢复状态，不能仅依靠一个显示值认定堵塞或出料。

当前算法通过静止基准、速度分组、滤波和门控降低工况影响，但未对温度、加速度、转角、首层间隙、材料含水量等建立独立多变量模型。异常是载荷推断，不能唯一识别喷嘴堵塞、送料打滑、机械惯性或床面接触。安全限制、误判率、响应时延、诊断匹配及坐标补偿必须按实际设备验收；主机保护不能替代硬件联锁。

## 12. 专项与源码定位

[系统架构](ARCHITECTURE.zh-CN.md) · [模型](FORCE_MODEL.zh-CN.md) · [堵头检测](JAM_DETECTION.zh-CN.md) · [断料](RUNOUT_DETECTION.zh-CN.md) · [诊断](DIAGNOSTIC.zh-CN.md) · [恢复](RECOVERY.zh-CN.md) · [保护](PROTECTION.zh-CN.md) · [事件](EVENTS.zh-CN.md) · [测试](TESTING.zh-CN.md)

| 算法阶段 | 源码 |
|---|---|
| 样本、特征及绝对力 | [signal_core](../src/filament_force/signal_core.py)、[protection](../src/filament_force/protection.py)、[protection_controller](../src/filament_force/protection_controller.py) |
| 模型、学习、统计及确认 | [force_model](../src/filament_force/force_model.py)、[learning_policy](../src/filament_force/learning_policy.py)、[band_detection](../src/filament_force/band_detection.py)、[confirmation](../src/filament_force/confirmation.py)、[detection_pipeline](../src/filament_force/detection_pipeline.py) |
| 诊断与动作 | [free_air](../src/filament_force/free_air.py)、[diagnostic_controller](../src/filament_force/diagnostic_controller.py)、[fault_controller](../src/filament_force/fault_controller.py) |
| 恢复与补偿 | [recovery](../src/filament_force/recovery.py)、[recovery_controller](../src/filament_force/recovery_controller.py)、[first_layer](../src/filament_force/first_layer.py)、[z_transaction](../src/filament_force/z_transaction.py) |
| 运行调度及模型保存 | [filament_force](../src/filament_force/filament_force.py)、[model_lifecycle](../src/filament_force/model_lifecycle.py) |
