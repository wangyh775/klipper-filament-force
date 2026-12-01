# 用户手册

简体中文 | [English](USER_GUIDE.md) · [首页](../README.zh-CN.md) · [配置参考手册](CONFIGURATION.zh-CN.md)

按[安装与升级](INSTALL.zh-CN.md)准备好插件后，建议先接通基础监控，再按需启用首层补偿和二次诊断。本页按一次实际调试的顺序说明操作。

![首次启用从基础监控开始，逐步加入可选功能](media/zh-CN/first-print-setup.svg)

## 1. 先启用基础监控

只加载 `[filament_force]`，把 `sensor` 和 `extruder` 指向本机的对象。确认称重标定、数据流和机台安全载荷。应用配置后，在控制台执行：

```gcode
FILAMENT_FORCE_QUERY
```

先看传感器是否就绪。空闲时尚未布防是正常状态，待实际打印和有效去皮后再确认。首次调试可以采用[参考手册里的完整基础段](CONFIGURATION.zh-CN.md#filament_force)。

## 2. 测热态去皮，再接入 PRINT_START

在目标打印温度、喷嘴浮空、挤出机构确认卸载且运动停止时，运行：

```gcode
FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1
```

将报告的有符号力写入基础段 `tare_reference_g`。每次打印在最后一次接触式探测结束、喷嘴移到浮空位置后、首个正向 E 动作之前执行 `FILAMENT_FORCE_TARE CONFIRM=1`。保留本机原有的升温、归位、探测和浮空运动顺序。在换刀导致旧参考失效后为新工具重新去皮。

## 3. 用健康打印学习

监督一次正常打印，覆盖你常用的 E 轴速度。用 `FILAMENT_FORCE_QUERY` 观察当前速度组窗口数、学习状态、`pending_validation` 和保存错误。缺少足够窗口时继续观察健康打印；模型读回之后也要等新窗口验证。材料、喷嘴、温度、PA 或称重结构改变时，按[模型参数](CONFIGURATION.zh-CN.md#模型学习与保存)使用独立 profile 并重新验证。

## 4. 按需增加可选功能

| 要启用的功能 | 做法 |
|---|---|
| 首层自动补偿 | 确认切片上报从 1 开始的有效层号，并验证正向补偿增大喷嘴间隙。再添加 [Z 补偿段](CONFIGURATION.zh-CN.md#filament_force_z_adjust)，设置机台适用的单次和累计限值。 |
| 人工浮空诊断 | 验证安全停车及出料路径，确定整段挤出可接受的距离。添加[诊断段](CONFIGURATION.zh-CN.md#filament_force_diagnostic)，保持 `auto: False`。 |
| 自动浮空诊断 | 在前一步就绪后，用实测的准备宏确认运动排空和间隙，再设 `auto: True`。 |
| 自动恢复 | 先验证本机暂停与恢复宏。明确设置 `auto_resume_enabled: True`，保留早期层人工处理范围。 |

### 换刀与耗材检查

在机台换刀动作前调用 `FILAMENT_FORCE_SUPPRESS_BEGIN`。拾取成功后调用 `FILAMENT_FORCE_SUPPRESS_END TOOL=<工具号>`，空停靠后调用不带 `TOOL` 的结束宏。之后重新取得有效去皮。宏定义见[参考手册](CONFIGURATION.zh-CN.md#g-code-宏)。主动耗材检查会执行回抽和复进，现场确认运动和温度之后再使用；结果由后续宏读取，因为 Klipper 先渲染当前宏的模板。

## 5. 处理一次故障暂停

先在控制台看 `last_trip_source`、保护状态、模型可信度和暂停归属，检查耗材、喷嘴或采样。需要进行浮空复判且已配置该段时，按[浮空诊断条件](DIAGNOSTIC.zh-CN.md)完成停车、间隙确认及诊断。排故后，普通暂停使用 `RESUME`，插件拥有的故障暂停使用 `FILAMENT_FORCE_RESUME`。出现未解决的 Z 账本时先空闲核对实际偏移。

## 常见问题

| 现象 | 从哪里查 |
|---|---|
| 启动或配置查询异常 | 核对实际 include、配置段和参数迁移，查看 Klippy 与 Moonraker 日志。 |
| 待机或打印时未布防 | 区分待机和实际打印，检查传感器、热态去皮、监控开关与抑制状态。 |
| 反复出现同类误判 | 保留故障来源和受力窗口，排查送料、温度、PA、流量与速度组后再调参数。 |
| 拒绝浮空诊断 | 核对暂停归属、同工具同温度、浮空间隙、距离及该故障是否已诊断。 |
| 浮空通过却没有恢复 | 核对恢复开关、层号、可信速度参考、恢复动作、尝试预算和 Z 账本。 |
| Z 补偿未触发 | 核对归位、实际层号、排队层号、触发高度、冷却和剩余预算。 |
| 远程事件缺失 | 先查看本地 `filament_force.events`，再检查订阅、保留队列和消费端去重。[事件协议](EVENTS.zh-CN.md)说明可见范围。 |

## 高级标定与误判处理

调试时使用 `FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0` 并保留 `klippy.log`。先处理真实故障和传感器异常，再决定是否重学。冷挤出标定属于可选的高载荷操作，仅在机台允许且现场监督时采用。命令、阈值和条件见[参考手册](CONFIGURATION.zh-CN.md#主动检查测试和标定)。
