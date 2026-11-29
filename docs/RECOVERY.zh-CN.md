# 诊断与恢复

简体中文 | [English](RECOVERY.md) · [首页](../README.zh-CN.md)

> 依据 #6/#7 整合后的 v0.2；配图为示意。自动诊断、恢复、Z 补偿均须显式启用，尚未完成实机验收。

![图 5. 两种堵头来源共享诊断入口。](media/zh-CN/05-strategies.svg)

*图 5. 两种堵头来源共享诊断入口。*
核心先暂停，再执行弱定义准备宏 `FILAMENT_FORCE_JAM_ACTION`，参数 TOOL、SOURCE、FORCE_G、E_SPEED、TARGET、FIRST_LAYER。设备安全停靠且 M400 后才可执行 `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`。默认不授权。`FILAMENT_FORCE_CONFIRMED_JAM_ACTION` 处理重复浮空高阻力，默认保持暂停并提示；新增 DIAG_MEAN_G、DIAG_PEAK_G、RESULT。断料独立处理。

![图 6. 物理解释，不是出料确证。](media/zh-CN/06-free-air.svg)

*图 6. 物理解释，不是出料确证。*

一次有限距离 G1 E 连续挤出，继承原去皮及冻结模型，独立距离窗口复用现有统计策略；诊断不学习。距离默认 0（禁止运动），速度默认 3 mm/s。超限采用与首次检测一致的持续力判据，立即发布事件，排空后保持暂停；原生 PAUSE 不保证取消已排队运动。正常受力不等同真实出料。

![图 8. 有限反馈策略，不是拟合的力—间隙曲线。](media/zh-CN/08-z-feedback.svg)

*图 8. 有限反馈策略，不是拟合的力—间隙曲线。*
恢复需显式启用、同工具/温度、明确层数、可信模型及实测 resume_gcode 或自定义 RESUME_ACTION。非首层不调 Z；首层还要求 first_layer_z_enabled 与原始归零/高度条件。同步调整兼容 PAUSE_STATE 的 base_position、homing_position、last_position，并核对恢复后原点。默认 +0.02 mm，单任务最多 3 次/0.06 mm，间隔 10 s。比较归一化异常：z_before > 0 且窗口口径可比时，改善率 = 1 − z_after/z_before。绝对峰值不可直接比较。首层两个正常窗口或普通三个完成验证；60 s 超时，低力/无改善/预算耗尽暂停。健康观测 60 s 后重置连续次数，不清零累计或 Z 预算。结束时仅在原点未改变时尝试撤销本模块偏移；崩溃后人工确认。

![图 9. 主要状态转换，运动均须满足条件。](media/zh-CN/09-fsm.svg)

*图 9. 主要状态转换，运动均须满足条件。*


## 精确的诊断及恢复条件

第 j 个距离窗口使用与正常打印相同的滑动均值滤波与基准相对力统计。诊断模型必须可信；后续异常撤销临时健康结论。只有足够连续健康窗口、同一工具及温度、运动排空且速度参考匹配才可能授权恢复。首层 Z 补偿关闭时保持暂停。

恢复额外要求 band/hard 来源（model_validation 不授权）、已知层数、两个可信速度组及全局参考、同活动挤出机、实际温度与目标温度分别距原正目标不超过 10 ℃、heater.can_extrude、实测恢复模板。VERIFYING 期间再次硬超限可诊断但不能自动恢复。首层还要求所有诊断窗口均值 ≤ first_layer_z_max_force。非首层采用普通次数预算，首层采用独立单任务 Z 预算。

VERIFYING 统计正常窗口及连续异常窗口。NONE 清除异常计数，异常清除正常计数；缺失/未验证参考清除正常计数，短段跳过。异常达 confirm_windows（默认 3）才判断重试：HIGH 且有预算、首层改善足够可重试；LOW 或改善不足停止验证。独立 60 s 超时即使无有效窗口也可暂停。并非每个 FAILED 都发 recovery_failed，亦须查询 recovery_state、recovery_failure。暂停请求不是硬件急停。


单任务累计自动恢复默认最多 10 次，独立于连续和 Z 预算。现行坐标账本、事务及代次保护见 [diagnostic recovery](diagnostic-recovery.zh-CN.md).
