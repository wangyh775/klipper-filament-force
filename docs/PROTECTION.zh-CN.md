# 独立安全保护机制

简体中文 | [English](PROTECTION.md) · [首页](../README.zh-CN.md)

> 当前 v0.2；配图为示意，实机验收待完成。

保护针对监测失效及不安全恢复状态，不是额外堵头算法。绝对力过载见 [堵头检测](JAM_DETECTION.zh-CN.md).

```mermaid
flowchart TD
 A["250 ms 看门狗"] --> B{"启用且实际打印？"}
 B -->|是| C{"数据流 / 基准 / 故障或Z不安全？"}
 C -->|是| D["代次所有权保护请求"]
 D --> E{"暂停确认？"}
 E -->|是| F["故障锁存；人工检查"]
 E -->|否 / 超时| G["请求 Klippy 停机"]
```

看门狗在启用且实际打印时运行；已确认暂停豁免，显式抑制仅在 MONITORING 有效。恢复宏运行不豁免实际打印。检测断流2 s、有效E后无基准3 s、未清理Z、绕过 pending_recheck。连续无效窗另排队保护。暂停阻塞于mutex且仍打印，达 sensor_timeout_s 升级；暂停确认失败请求停机。代次保护隔离旧回调。不保证硬件实时停机。

## 采样及基准质量

拒绝非有限、非递增时间戳，及相对 MCU 估计打印时间过旧或超前0.1 s以上样本（可用时）。主机单调时间计算到达年龄。稳定空闲基准至少5点、时长≥baseline_time、极差≤baseline_max_span_g、相邻间隔≤0.1 s；违规重置。完成E窗样本数≥window_min_samples、间隔≤window_max_sample_gap_s、观测跨度+轮询+sample_max_age_s≥E窗时长。属于保守覆盖而非严格运动同步。默认间隔超0.05 s中断硬力计时。无效窗清证据并冻结学习/验证；连续 confirm_windows 个无效窗排队保护。空窗无评分。基准超时限制而不消除盲区。

```ini
sensor_timeout_s: 2.0
sample_max_age_s: 1.0
window_max_sample_gap_s: 0.05
window_min_samples: 5
baseline_time: 0.15
baseline_max_span_g: 100.0
baseline_timeout_s: 3.0
confirm_windows: 3
diagnostic_max_sample_gap_s: 0.05
diagnostic_shutdown_on_limit: True
```

均归入 [filament_force]。诊断超限默认请求主机停机，不保证运动瞬停。传感器故障尽力发布 sensor_fault 与 recovery_failed 转换。检查 protection_fault、sensor_last_sample_age_s、window_quality、invalid_windows。保护故障不授权自动恢复。排除接线、时间戳、基准及坐标问题后监督恢复。Z账本和恢复前基准见 [恢复](RECOVERY.zh-CN.md).
