# 挤出力检测、诊断与恢复原理

简体中文 | [English](principles.md)

首次堵头判断仅有硬力与统计两种核心算法；滑动时间滤波、E 距离窗、模型历史及确认计数详见 [首次堵头检测算法与配置](JAM_DETECTION.zh-CN.md).

本文描述 v0.2 候选版已实现的算法，不是未来规划。图为原理示意，曲线为合成数据。主机保护不能替代硬件联锁。

## 1. 系统架构

```mermaid
flowchart TD
 A["标定称重传感器"] --> S["signal_core: 受力与 E 窗口"]
 E["E 位置及时间"] --> S
 A --> H["protection_controller"]
 S --> Q{"窗口合格？"}
 Q -->|是| P["detection_pipeline"]
 Q -->|重复无效| H
 P --> M["force_model / learning_policy"]
 P --> B["band_detection / confirmation"]
 B --> F["fault_controller / IncidentContext"]
 H --> F
 F --> D["diagnostic_controller / free_air"]
 D --> R["recovery_controller / Z transaction"]
 R --> F
 M --> J["model_codec / json_store"]
 F --> T["event_adapter / EventJournal"]
 T --> N["Moonraker"]
 F --> G["Klippy 动作与停机"]
 R --> G
```

纯算法独立，执行控制器仍由共享 Klippy 宿主协调。Moonraker 可选转发与本地保护解耦。

## 2. 受力信号及窗口

测量力包含预紧、挤出阻力、惯性、接触及振动。建立静止基准力 F0 后，对正向 E 距离窗口内 n 个滑动均值样本计算：

$$L=\frac{1}{n}\sum_{i=1}^{n}|\bar F_i-F_0|$$

排除回抽及等量复进；长时间空闲清除未完成窗口。样本数、时间覆盖及间隔必须合格。空闲后首个短窗口跳过评分和学习。未实现独立层数、转角或加减速门控。

## 3. 模型学习与统计检测

按工具和 E 速度分组（默认边界 1、2、4、7 mm/s）。各参考最多 16 个滚动窗口，5 个即成熟。全局参考负责 LOW；组间不插值。均值及总体标准差：

$$\mu=\frac{1}{N}\sum_j L_j,\qquad \sigma=\sqrt{\frac{1}{N}\sum_j(L_j-\mu)^2}$$

$$\sigma_{eff}=\max(\sigma,\delta,0.08|\mu|)$$

$$H=\mu+\max(k\sigma_{eff},0.5\delta),\quad D=\min(r\mu,D_{max})$$

k 为 high_sigma，δ 为 min_delta_g，r 为 drop_ratio，Dmax 为 runout_max_level_g。HIGH：速度组 L > H；LOW：全局 L ≤ D 且 μ ≥ δ。默认连续三个有效异常窗口确认。独立硬力保护判断满足工况门控的瞬时绝对基准差及持续时间（默认 0.15 s），采样间断清除持续时间证据。

![受力统计阈值示意（非实测）](media/force-bands.zh-CN.svg)

仅为示意，假设两套参考均值均为 500 g、标准差 20 g，则有效标准差 40 g，高阈值 660 g，低阈值 80 g。实际两套参考不同。

```mermaid
flowchart TD
 A["有效正向 E 窗口"] --> B{"短线段或非有限值？"}
 B -->|是| S["跳过评分及学习"]
 B -->|否| C["恢复校验与更新前双参考门控"]
 C --> D["按学习准入更新速度组"]
 D --> H["更新后速度组 HIGH 评分"]
 H --> L["全局 LOW 评分及更新"]
 L --> K{"连续异常或持续不匹配？"}
 K -->|是| F["故障暂停"]
 K -->|否| A
```

先用更新前参考交叉门控，避免一套参考将另一套识别的异常学入模型。成熟后仅接纳正常且不低于均值 90% 的样本。HIGH 使用更新后速度组，LOW 使用全局历史。短窗口不累加确认；长间隔清除证据。恢复模型冻结学习，连续三窗匹配解除校验；持续不匹配暂停。初次学习仍需人工保证正常，数量成熟不代表收敛。

## 4. 诊断恢复与坐标事务

```mermaid
flowchart TD
 A["HIGH / 硬力 / 模型不匹配"] --> B["确认故障暂停"]
 B --> C{"明确安全浮空？"}
 C -->|否| X["保持暂停，人工检查"]
 C -->|是| D["基准力及 2–3 次挤出脉冲"]
 D --> E{"诊断结果"}
 E -->|重复高力| F["CONFIRMED_JAM"]
 F --> X
 E -->|低力、混合、缺样或超限| X
 E -->|受力兼容| G{"恢复授权且所有门控通过？"}
 G -->|否| X
 G -->|是| H{"明确首层？"}
 H -->|是| I["有限 Z 补偿事务"]
 H -->|其他已知层| J["不改变 Z"]
 I --> K["恢复并确认"]
 J --> K
 K --> L["冻结学习；健康窗口验证"]
 L -->|通过| M["MONITORING"]
 L -->|失败| X
 L -->|有限重试| B
```

浮空受力正常不证明真实出料。诊断及自动恢复默认关闭。要求实测安全力上限、明确浮空、可信参考、同工具同温度及兼容宏。恢复验证冻结学习，首层默认两个健康窗、其他三个。

```mermaid
flowchart TD
 A["检查 PAUSE_STATE 与 Z 限位"] --> B["持久化补偿意图"]
 B --> C["暂存修正坐标"]
 C --> D["恢复并读取实际原点"]
 D -->|符合预期| E["提交账本及计数"]
 D -->|旧原点且状态未被替换| F["回滚"]
 D -->|无法确认| G["uncertain：人工核对"]
```

默认 0.02 mm/次、最多三次、累计 0.06 mm。验证正向实际增加间隙。账本独立于模型；上次进程未清理记录须人工核对。

## 5. 验证与限制

候选版 0ef48ecf 已通过 218 项自动化测试（含 14 组差分测试）。实机验收仍未完成。没有新增回弹检测、多变量模型或 MPC。

[配置参数](CONFIGURATION.zh-CN.md) · [诊断恢复](diagnostic-recovery.zh-CN.md) · [模块架构](algorithm-boundaries.zh-CN.md) · [H validation](H_VALIDATION.md)
