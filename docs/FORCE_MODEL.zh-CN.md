# 挤出力模型与自适应学习

简体中文 | [English](FORCE_MODEL.md) · [首页](../README.zh-CN.md)

> 当前 v0.2；配图为示意，实机验收待完成。

![速度分组参考](media/zh-CN/04-bins.svg)

## 滑动时间滤波

$$R_i=\frac{1}{n_i}\sum_{t_i-T_r\le t_j\le t_i}F_j,\qquad T_r=0.05\,\mathrm{s}$$

滑动均值在活动 E 窗口内随有效样本时间戳推进。E 窗清零时滤波样本队列也清空，不跨窗口连续滤波。假设均匀 660 SPS，50 ms 约含 33 个样本，实际取决于时间戳及窗起点。该滤波只平滑受力，不直接判断堵头。

## 基于进给距离的受力特征

$$S_k=\sum_{j\in k}\Delta E_j^+\ge L_E,\qquad L_E=7\,\mathrm{mm}$$

$$x_k=\frac{1}{N_k}\sum_{i\in k}|R_i-F_0|,\qquad \bar v_k=\frac{\sum_{j\in k}v_j\Delta E_j^+}{\sum_{j\in k}\Delta E_j^+}$$

E 指耗材指令位移，不是 XY 路径长度或真实熔体流量。主机默认 250 ms 轮询 E；有效累计达到 7 mm 即输出一个特征并重置累计器，超出目标的余量不保留。相邻完成窗非重叠，不是滑动 7 mm 窗。排除回抽及等量复进，长空闲清除未完成窗；空闲后首窗短于 min_learn_s 时同时跳过学习及评分，连续挤出不单因时长短而跳过。样本数量、间隔、覆盖须合格；空窗不评分。

## 挤出力模型

每工具按距离加权 E 速度硬分组，边界为 1、2、4、7 mm/s。每组以有限 FIFO 保存接纳的窗口特征，默认容量 16、5 个即按数量成熟；相邻组不插值。这是受力与 E 速度的统计映射，不是温度/流量/压力解析模型。使用总体标准差。

$$\mu_b=\frac1m\sum_{j=1}^{m}x_j,\qquad \sigma_b=\sqrt{\frac1m\sum_{j=1}^{m}(x_j-\mu_b)^2}$$

更新前以成熟速度组及全局断料参考交叉门控。成熟后只接纳正常且不低于对应均值 90% 的窗口。HIGH 采用更新后的速度组参考（包含本次刚成熟的组），随后进行全局 LOW。初次学习依赖有效、人工监督的正常数据及适用交叉门控；5 个窗口不代表统计收敛。未实现独立加速度、转角、层数或回弹特征。

## 学习与持久化生命周期

```mermaid
flowchart TD
 A["合格 E 窗"] --> B{"历史参考待验证？"}
 B -->|是| V["验证；冻结学习"]
 V -->|持续失配| P["保守故障暂停"]
 V -->|三次匹配| A
 B -->|否| C{"更新前交叉参考准入？"}
 C -->|否| D["保留参考"]
 C -->|是| E["成熟：正常且不低于均值90%"]
 E --> F["有限 FIFO；更新统计"]
 D --> G["HIGH 评分再全局 LOW"]
 F --> G
 F --> J["分离快照及原子 JSON"]
```

每工具另有全局 LOW 历史。更新前成熟速度组必须为 NONE，成熟全局参考不得为 LOW；成熟历史接纳正常且不低于均值90%的特征。未成熟数据不能独立证明健康。恢复速度组要求 NONE 且 |x−μ| ≤ max(3σ, δ, 0.15μ)。恢复全局参考优先已知速度组一致性，否则使用自身容差，并要求非 LOW。连续三个匹配窗通过，持续失配达到 confirm_windows 可暂停而非重新学习。相关参考待验证期间冻结学习。

Schema 1 快照存指纹、saved_at 及每工具历史。默认 ~/printer_data/config/filament_force_model.json；非默认 profile 在扩展名前追加 SHA-256 前24位。成熟参考恢复待验证，未成熟历史重置。缺失、无效、不兼容模型重新学习。reactor 分离快照，单写线程，临时文件、fsync、原子 replace、Linux 目录 fsync。默认60 s周期保存，成熟及任务结束检查点；失败保留 dirty 并报告状态。故障锁存和恢复状态不持久化，Z账本独立。

指纹覆盖 profile、sensor、extruder、速度组、历史、采样、基准与统计评分参数。部分 SET 重建历史；CFG 不一致可导致指纹拒绝。材料、喷嘴、温度、PA 或探头结构/标定改变后换 profile。待处理故障禁止 RESET。

```ini
speed_bins: 1.0, 2.0, 4.0, 7.0
history_n: 16
min_learn_windows: 5
model_persistence: True
model_profile: default
model_file: ~/printer_data/config/filament_force_model.json
model_save_interval: 60.0
debug_log: False
quiet: False
```

合入 [filament_force]。FILAMENT_FORCE_QUERY 查看 model_state、model_save、model_save_error、pending_validation、learned、windows；FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0 临时开启详细日志。

[配置](CONFIGURATION.zh-CN.md) · [堵头检测](JAM_DETECTION.zh-CN.md) · [断料](RUNOUT_DETECTION.zh-CN.md)
