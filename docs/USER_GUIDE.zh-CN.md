# 用户手册

简体中文 | [English](USER_GUIDE.md) · [首页](../README.zh-CN.md)

> 依据 #6/#7 整合后的 v0.2；配图为示意。自动诊断、恢复、Z 补偿均须显式启用，尚未完成实机验收。

## 调试顺序

1. 检查称重标定、硬件安全载荷和独立联锁。监督试打前先在 `PRINT_START` 接入[热态去皮](CONFIGURATION.zh-CN.md#热态去皮)，在健康打印时学习实际速度组。
2. FILAMENT_FORCE_QUERY 查看 enabled（空闲可能未布防）、模型状态、待验证、各组窗口数量、保存错误。
3. JAM 后检查打印与暂停状态，安全停靠后才在已标定安全上限条件下诊断。高阻力需排故后人工恢复，不要通过清模型掩盖异常。
4. 自动动作启用前分别验证诊断运动、同温度参考、恢复路径和 Z 方向。

## 命令

| G-code | 用途 |
|---|---|
| `FILAMENT_FORCE_QUERY` | 模型及恢复状态 |
| `FILAMENT_FORCE_SET [ENABLE=0/1]` | 运行时配置 |
| `FILAMENT_FORCE_RESET [TOOL=n]` | 清除历史并保存 |
| `FILAMENT_FORCE_CAL_OH_SHIT [MAX_TEMP=50] [EXTRUDE=8] [SPEED=2] [MARGIN=0.5] [APPLY=1]` | 冷挤出标定，仅监督执行 |
| `FILAMENT_FORCE_TEST_RUNOUT RETRACT=<mm> TEMP=<C>` | 监督断料测试 |
| `FILAMENT_FORCE_CHECK_SPIKE` | 耗材存在主动检查，非实时堵头 |
| `FILAMENT_FORCE_DIAGNOSE CLEARANCE=1 [RECOVER=1]` | 浮空诊断；默认不恢复 |
| `FILAMENT_FORCE_DIAG_READY CLEARANCE=1` | 准备宏内安全授权 |
| `FILAMENT_FORCE_PAUSE` | 请求模块所有的故障暂停 |
| `FILAMENT_FORCE_Z_ACK CONFIRM=1` | 空闲且人工核对实际坐标后确认账本；不移动 |
| `FILAMENT_FORCE_RESUME [VELOCITY=v]` | 故障恢复 |
| `FILAMENT_FORCE_SET_TOOL TOOL=n` | 活动工具 |
| `FILAMENT_FORCE_SUPPRESS ENABLE=0/1` | 换刀抑制 |
| `FILAMENT_FORCE_SUPPRESS_BEGIN / END [TOOL=n]` | 换刀示例宏 |

冷标定主动推压冷喷嘴并绕过温度挤出门控，可能损伤耗材、传感器和送料器；只在已知安全载荷且监督下执行，禁止打印时运行。APPLY=0 仍有运动。SAVE_CONFIG 保存接受的阈值。主动存在检查采用回抽/复进峰值；Jinja 同宏预渲染，结果在后续宏读取。

## 高级标定与误判处理

冷标定为可选高级功能，不是装机必做步骤。标定过程绕过低温挤出限制，且不走普通绝对力检测；APPLY=0 仍运动。建议值=峰值×MARGIN，只有峰值和建议值均高于当前阈值才接受，不能降低阈值。未验证送料器、称重和高温热端承载能力时不执行。优先独立确定安全力限制，再监督正常打印。疑似误判先保留日志、模型，检查 PA、流量、温度及送料路径并诊断；仅在机械故障排除且参考确实失效时 RESET 并监督重新学习。禁止把 RESET 后直接 RESUME 当作常规处理。

## 分阶段启用方案

| 方案 | Z 补偿段 | 诊断段 | `auto` | `auto_resume_enabled` |
|---|---|---|---|---|
| 基础监控 | 省略 | 省略 | — | — |
| 监督下手动浮空诊断 | 省略 | 添加 | False | False |
| 自动浮空诊断 | 省略 | 添加 | True | False |
| 前 N 层在线补偿 | 添加 | 按需添加 | 按实机验证 | 按实机验证 |
| 诊断通过后自动恢复 | 按需添加 | 添加 | True | True |

[全功能示例](../filament_force.cfg)启用了两个可选段和自动恢复。首次调试时可以只保留基础段，逐段加入经过实机验证的功能。浮空诊断仍要求确认故障暂停和浮空间隙，自动恢复还需要经过验证的动作与运行时门控。详见[配置手册](CONFIGURATION.zh-CN.md)。

## 换刀与人工恢复接口

换刀前 FILAMENT_FORCE_SUPPRESS_BEGIN，拾取后 FILAMENT_FORCE_SUPPRESS_END TOOL=n，仅停放后无工具时不带 TOOL。单工具一般无需使用。普通暂停使用原生 RESUME，故障暂停在排除原因后使用 FILAMENT_FORCE_RESUME；默认恢复动作调用原生 RESUME 时，不得在原生宏中反向调用故障恢复命令。原 INDX 及恢复宏完整示例保留于 [英文手册](USER_GUIDE.md#existing-toolchanger-and-manual-resume-integration)，使用前核对本机宏名称、坐标及路径。

主动检查支持 SPIKE_G、RETRACT、EXTRA_PRIME、FEEDRATE（mm/s）；默认回抽3 mm、复进3.2 mm，后续宏读取 last_probe_spike、last_probe_delta_g。不得在正常打印中执行。待处理故障拒绝 RESET；其他情况清除选定工具/全部历史并提交保存检查点。见[模型](FORCE_MODEL.zh-CN.md)与[恢复](RECOVERY.zh-CN.md)。
