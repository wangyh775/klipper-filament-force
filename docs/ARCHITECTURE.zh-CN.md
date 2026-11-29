# 系统架构与模块职责

简体中文 | [English](ARCHITECTURE.md) · [首页](../README.zh-CN.md)

> 当前 v0.2 实现；配图均为示意，实机验收仍待完成。

![系统概览](media/zh-CN/01-system.svg)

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

| 模块 | 职责 |
|---|---|
| `signal_core / calibration / context` | 信号、校准、工况 |
| `force_model / learning_policy` | 滚动统计与学习准入 |
| `band_detection / confirmation` | 只读评分及确认状态 |
| `detection_pipeline` | 既有顺序协调，组合而非继承 |
| `force_signal / detection_policy` | 兼容导出 |
| `protection / protection_controller` | 硬力持续、基准和看门狗 |
| `incident / pause_context / fault_controller` | 故障及暂停所有权、执行 |
| `free_air / diagnostic_policy / diagnostic_controller` | 脉冲分析、规划、执行 |
| `first_layer / z_strategy / z_transaction / z_ownership` | 资格、固定步长、事务、账本 |
| `recovery / recovery_controller` | 验证算法及执行 |
| `model_codec / model_store / model_lifecycle / json_store` | 协议、适配、保存、原子 IO |
| `events / event_adapter / filament_force_events.py` | 日志、事件接口、Moonraker 转发 |
| `filament_force.py` | 宿主状态及调度 |

ToolForceHistory 组合 RollingForceHistory 与 ConfirmationState。纯算法可独立导入。控制器仍共享具体宿主状态，尚未完全依赖倒置。PR #6 增强采样指纹，早期 main 模型可能不兼容；PR #7 保留 #6 协议及指纹。无 Monitor 依赖或新算法。

纯算法可独立导入，不加载 Klippy 适配器（延迟入口）。执行控制器共享类型化具体宿主字段，并非独立安装插件。IncidentContext 是本地元数据，代次保护使旧回调失效，PauseContext 与 pending actions 管理故障锁存，公开 incident_id 由事件产生；不能混同这些身份。模型快照在 reactor 分离、单线程写盘；JSON 存储独立于模型/Z 协议。本地保护不依赖 Moonraker 或外部消费者，仅事件可选远程转发。

[模型](FORCE_MODEL.zh-CN.md) · [保护](PROTECTION.zh-CN.md) · [事件](EVENTS.zh-CN.md) · [验收](TESTING.zh-CN.md)
