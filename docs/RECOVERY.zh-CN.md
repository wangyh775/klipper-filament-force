# 故障暂停、恢复及在线 Z 补偿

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

## 在线补偿

加入 `[filament_force_z_adjust]` 启用在线补偿。 `z_adjust_first_layers` 配置从第 1 层起允许补偿的层数。绝对力持续超限用固定步长，默认 +0.05 mm。统计高力默认按实际力与同速度组期望力的差值及实测力–间隙斜率计算，也可选固定步长。默认单任务共用 3 次、累计 +0.15 mm，每次最多 +0.05 mm。

Z 运动到达计划执行时间、偏移核对成功后，按原规则重新检测。默认每窗口 7 mm、连续 3 个有效高力窗口。保留本次去皮和模型。无可用补偿时，确认堵头就暂停做浮空诊断，`manual_recovery_layers` 范围内的故障诊断后由人工恢复。任务结束且原点相符时，插件只撤销它施加的偏移。

## 诊断与恢复条件

浮空诊断使用与打印相同的绝对力阈值、超限时间及统计规则，默认 7 mm/窗口、连续 3 个高力窗口。诊断始终使用独立计数和冻结模型。只有足够可信的健康窗口、同一工具、温度、运动排空且速度参考匹配，才有资格进入恢复判断。`manual_recovery_layers` 范围内的故障保持暂停。后续层只有启用自动恢复并提供实测恢复宏时才可有限恢复。单任务累计自动恢复默认最多 10 次，与 Z 预算分别累计。

## 恢复前基准与次数预算

先执行恢复准备宏，再采集 0.8 s 的静止力并留出数据到达时间。缺样、运动、上下文改变、力超限或相对任务去皮值漂移，均拒绝自动恢复。保留原有的有效去皮。自动尝试在准备前计数，失败也计入。默认连续最多自动尝试 2 次，单任务 10 次。稳定健康打印可重置连续次数，单任务累计保留。恢复验证冻结参考模型，默认在 60 s 内取得 3 个健康窗口。

## Z 补偿事务

在线补偿先持久化写入 Z 账本，再提交原生 `SET_GCODE_OFFSET` 运动，核对实际原点并等到计划动作执行完毕后提交账本。记录不完整或存在歧义时禁止自动恢复。故障或重启后，待机器空闲且实际坐标经人工核对，再用 `FILAMENT_FORCE_Z_ACK CONFIRM=1` 确认。该命令不移动机器。任务退出时，只有原点仍匹配才撤销插件拥有的补偿。

[配置](CONFIGURATION.zh-CN.md) · [浮空诊断](DIAGNOSTIC.zh-CN.md) · [保护](PROTECTION.zh-CN.md) · [事件](EVENTS.zh-CN.md) · [验收](TESTING.zh-CN.md)
