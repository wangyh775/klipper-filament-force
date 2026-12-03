# 首层自动补偿

简体中文 | [English](Z_ADJUSTMENT.md) · [首页](../README.zh-CN.md)

加入 `[filament_force_z_adjust]` 即启用在线补偿。它在打印中、故障暂停之前尝试增大喷嘴间隙。`z_adjust_first_layers` 从第 1 层计数。

## 触发门控与三种 Z 量

只处理绝对力持续超限或统计高力确认的堵头。实际触发层和动作排队所在的层均须在范围内，加上有效去皮、工具、打印状态、Z 归位、冷却间隔和预算等门控。插件同时核对 G-code Z 条件和实际运动目标的轴限位。

![G-code Z 上限、单次抬升和累计偏移](media/zh-CN/z-clearance.svg)

- `first_layer_z_max_height` 约束触发时的 G-code Z。省略时适用其余条件。
- `first_layer_z_step` 是固定策略请求的单次抬升量。
- `first_layer_z_max_total` 约束单任务累计的插件偏移，独立于当前 G-code Z。

## 补偿量怎么计算

绝对力路径走固定步长。统计高力可选固定步长或力差策略。力差策略把实测力减同速度组期望力，再除以实测的力与间隙斜率。单次硬上限为 0.05 mm，并受剩余累计预算约束。可信期望不足、步长非正或已无预算时，本次无可用补偿。示例和全部参数见[配置参考](CONFIGURATION.zh-CN.md#filament_force_z_adjust)。

## 运动确认、复检与撤销

![偏移意图、运动确认、提交和人工核对](media/zh-CN/z-offset-ledger.svg)

1. 持久化原点、预期值和本次偏移意图。
2. 提交原生 `SET_GCODE_OFFSET` 动作，核对偏移和计划完成时刻。
3. 运动确认后提交账本，清除旧证据，按基础判据复检。健康窗口数沿用 `recover_windows`。持续堵头且无法补偿时进入[故障暂停与浮空诊断](DIAGNOSTIC.zh-CN.md)。
4. 任务退出且原点仍一致时，仅撤销插件拥有的部分。失败或重启留下歧义时，空闲下核对实际坐标后再用 `FILAMENT_FORCE_Z_ACK CONFIRM=1` 确认记录。

启用前按[用户手册](USER_GUIDE.zh-CN.md)核对正向 Z 补偿确实增大喷嘴间隙。
