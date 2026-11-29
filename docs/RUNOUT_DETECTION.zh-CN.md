# 断料与送料丢失检测

简体中文 | [English](RUNOUT_DETECTION.md) · [首页](../README.zh-CN.md)

> 当前 v0.2；配图为示意，实机验收待完成。

## 统计 LOW

每工具独立全局模型跨 E 速度；使用合格正向 E 特征，不使用速度组 HIGH 阈值。低力可能为断料、打滑或负载消失，不能唯一定位原因。

$$D=\min(r\mu_g,D_{\max}),\qquad \mathrm{LOW}\iff \mu_g\ge\delta\ \land\ x_k\le D$$

均值低于 δ 时禁用 LOW。r=drop_ratio 0.35，Dmax=runout_max_level_g 80 g，δ=min_delta_g 15 g；μg=500 g 时 D=80 g，降至150 g不构成 LOW。全局历史5窗成熟、容量16。LOW用更新前参考；默认连续三个有效 LOW 确认；全局 HIGH 映射 NONE 并清计数。共用质量、跳过及间隔规则。LOW 同时限制学习。断料发 runout_detected，执行可选 runout_gcode 并请求故障暂停，不进入自动 JAM 诊断恢复。

```mermaid
flowchart TD
 A["合格 E 窗"] --> B{"全局参考成熟？"}
 B -->|否| C["允许时学习"]
 B -->|是| D{"LOW?"}
 D -->|是| E["累加 LOW 计数"]
 E --> F{"达到确认数？"}
 F -->|是| G["runout_detected / 故障暂停"]
 F -->|否| A
 D -->|否| H["清计数；允许时学习"]
```

## 主动耗材存在检查

FILAMENT_FORCE_CHECK_SPIKE 主动回抽/复进；存在指示 max(|Fpeak−F1|, |F2−F1|) ≥ probe_spike_g，F1 为回抽后、F2 为最终力。属于主动启发式，不是连续回弹检测或出料确证。会执行运动，须安全浮空、温度及人工确认。FILAMENT_FORCE_TEST_RUNOUT 为独立监督试验。

```ini
drop_ratio: 0.35
runout_max_level_g: 80.0
min_delta_g: 15.0
confirm_windows: 3
recover_windows: 2
probe_retract_mm: 3.0
probe_extra_prime_mm: 0.2
probe_spike_g: 50.0
probe_feedrate: 30.0
```

[模型](FORCE_MODEL.zh-CN.md) · [堵头检测](JAM_DETECTION.zh-CN.md) · [故障生命周期](RECOVERY.zh-CN.md)
