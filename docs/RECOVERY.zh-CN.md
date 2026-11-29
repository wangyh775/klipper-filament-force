# 故障暂停、恢复及首层 Z 补偿

简体中文 | [English](RECOVERY.md) · [首页](../README.zh-CN.md) · [系统架构](ARCHITECTURE.zh-CN.md)

> 当前 v0.2 实现；配图均为示意，实机验收仍待完成。

## 独立故障生命周期与执行宏

原生 PAUSE/RESUME 不变。FILAMENT_FORCE_PAUSE 请求模块所有的暂停（manual 原因，不伪造堵头）；自动检测使用同一内部路径。FILAMENT_FORCE_RESUME 只授权已确认的模块故障暂停恢复，不恢复普通暂停。自动恢复复用执行宏，不抢占外部已暂停任务。

```ini
[gcode_macro FILAMENT_FORCE_PAUSE_ACTION]
gcode:
    PAUSE

[gcode_macro FILAMENT_FORCE_RESUME_ACTION]
gcode:
    RESUME {("VELOCITY=" ~ params.VELOCITY) if "VELOCITY" in params else ""}
```

两者均为可选弱定义宏，省略时用默认实现。默认恢复优先既有 resume_gcode，否则原生 RESUME。两者收到 REASON，恢复另有 MODE 和可选 VELOCITY。禁止在动作宏中调用其自身生命周期命令。须确认实际暂停/恢复；原生暂停标志清除后恢复最多等 2 s 更新 print_stats。异常或超时保留锁存并升级保护。原生 RESUME 未拦截，看门狗检测绕过但非瞬时。故障暂停期间普通 PAUSE 无宏协作无法区分重复指令。待处理故障禁止模型重置。pause_context 记录 ID、所有者、原因、故障关联、阶段及确认；resumed 是历史，任务重置清除。只有确认转换才发模块 pause/resume 事件。

## 恢复条件及有限 Z 策略

![图 8. 有限反馈策略，不是拟合的力—间隙曲线。](media/zh-CN/08-z-feedback.svg)

*图 8. 有限反馈策略，不是拟合的力—间隙曲线。*
恢复需显式启用、同工具/温度、明确层数、可信模型及实测 resume_gcode 或自定义 RESUME_ACTION。非首层不调 Z；首层还要求 first_layer_z_enabled 与原始归零/高度条件。同步调整兼容 PAUSE_STATE 的 base_position、homing_position、last_position，并核对恢复后原点。默认 +0.02 mm，单任务最多 3 次/0.06 mm，间隔 10 s。比较归一化异常：z_before > 0 且窗口口径可比时，改善率 = 1 − z_after/z_before。绝对峰值不可直接比较。首层两个正常窗口或普通三个完成验证；60 s 超时，低力/无改善/预算耗尽暂停。健康观测达到 60 s 且至少三个健康窗口后重置连续次数，不清零累计或 Z 预算。结束时仅在原点未改变时尝试撤销本模块偏移；崩溃后人工确认。

![图 9. 主要状态转换，运动均须满足条件。](media/zh-CN/09-fsm.svg)

*图 9. 主要状态转换，运动均须满足条件。*


恢复额外要求 band/hard 来源（model_validation 不授权）、已知层数、两个可信速度组及全局参考、同活动挤出机、实际温度与目标温度分别距原正目标不超过 10 ℃、heater.can_extrude、实测恢复模板。VERIFYING 期间再次硬超限可诊断但不能自动恢复。首层还要求所有诊断脉冲均值 ≤ first_layer_z_max_force。非首层采用普通次数预算，首层采用独立单任务 Z 预算。

VERIFYING 统计正常窗口及连续异常窗口。NONE 清除异常计数，异常清除正常计数；缺失/未验证参考清除正常计数，短段跳过。异常达 confirm_windows（默认 3）才判断重试：HIGH 且有预算、首层改善足够可重试；LOW 或改善不足停止验证。独立 60 s 超时即使无有效窗口也可暂停。recovery_failed 尽力投递，亦须查询 recovery_state、recovery_failure。暂停请求不是硬件急停。



自动恢复还需明确浮空、兼容诊断及可信参考；见 [诊断](DIAGNOSTIC.zh-CN.md).

首层固定步长及再次补偿的定量条件（默认值）：

$\Delta Z=0.02\ \mathrm{mm},\qquad Z_{\mathrm{sum}}+\Delta Z\le0.06\ \mathrm{mm}$

$z_{\mathrm{after}}\le(1-\eta)z_{\mathrm{before}},\qquad \eta=0.15,\quad z_{\mathrm{before}}>0$

初次硬力来源不具有可比的 before_z，不能据此自动重复首层补偿。自动验证期间冻结学习，缺失或待校验参考、无效窗清除证据；相邻观测间隔非正或超过 confirm_max_gap_s 时清除证据。人工排故后，经模块恢复入口确认实际恢复即返回监督监测，不进入自动专用验证。停机、取消或任务结束退出当前任务，不支持跨重启续打。

## 恢复前基准与次数预算

recover_gcode 和 M400 后采集新静止基准 0.8 s，预留 0.25 s 到达时间。缺样/间隔、运动或上下文变化、超限、相对诊断基准漂移超过 baseline_max_span_g 均拒绝自动恢复。保留已验证基准至重新布防；恢复宏运动不学习。人工恢复须监督，基准看门狗限制而非消除盲区。自动尝试在准备前计数，即使基准/恢复失败也计数。连续自动、普通连续、故障链、单任务自动累计、人工计数独立；单任务默认 10 次含首层。健康打印仅清连续计数；非验证中新故障清链计数；任务重置清全部。人工恢复不清自动预算。重试须代次及 VERIFYING 一致，首层再补偿还须同速度组、速度偏差不超过 20% 及改善足够。

## Z 补偿事务

![Z 补偿持久化事务](media/zh-CN/recovery-flow.svg)

Z 账本为独立于模型 profile 的崩溃持久化 JSON。修改 PAUSE_STATE 前暂存并 fsync；仅实际原点符合期望才提交。回滚要求旧原点及保存状态身份不变。空闲清理仅原点匹配时 MOVE=0，核对后清除。旧进程未完成、损坏或歧义记录置 cleanup_pending/uncertain 并阻止自动恢复；看门狗保护新任务。禁止跨重启自动撤销。取消受影响任务，空闲人工核对实际坐标后 FILAMENT_FORCE_Z_ACK CONFIRM=1；ACK 不移动或修改坐标。写盘失败锁定恢复。检查 applied_mm、staged_step_mm、origin_mm、before_mm、expected_mm、cleanup_pending、uncertain。须实机验证文件系统延迟和正向间隙方向。

## 配置

```ini
auto_resume_enabled: False
auto_resume_max_attempts: 2
auto_resume_job_max_attempts: 10
auto_resume_reset_s: 60.0
auto_resume_verify_windows: 3
recovery_verify_timeout: 60.0
first_layer_z_enabled: False
first_layer_z_step: 0.02
first_layer_z_max_adjustments: 3
first_layer_z_max_total: 0.06
first_layer_z_cooldown_s: 10.0
first_layer_z_max_height: 0.60
first_layer_z_max_force: 2000.0
first_layer_verify_windows: 2
first_layer_min_improvement: 0.15
z_ownership_file: ~/printer_data/config/filament_force_z_ownership.json
```

[完整配置](CONFIGURATION.zh-CN.md) · [保护](PROTECTION.zh-CN.md) · [事件](EVENTS.zh-CN.md) · [验收](TESTING.zh-CN.md)
