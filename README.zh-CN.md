<p align="center">
  <img src="docs/media/logo.svg" width="180" alt="filament_force">
</p>

# filament_force

简体中文 | [English](README.md)

基于称重传感器的 Klipper/Kalico 挤出异常检测、故障诊断与有限恢复框架。运行于 Klippy，支持可选 Moonraker 事件转发，无需重新编译 MCU，不依赖外部 Monitor。

![01 系统总体架构图：输入、检测、故障处理与外部接口](docs/media/zh-CN/01-system.svg)

## 核心功能

- 首次堵头检测：绝对力超限持续判定、自适应速度组模型 HIGH 统计判定。
- 独立全局 LOW 断料检测及主动耗材存在检查。
- 滚动挤出力模型、独立 profile 持久化及恢复校验。
- 可选浮空二次诊断、独立故障暂停/恢复宏、有限恢复及首层 Z 事务。
- 独立监测健康看门狗及带有限受力轨迹的原生事件。

![检测窗口结构](docs/media/jam-windows.zh-CN.svg)

## 文档导航

| 分类 | 文档 |
|---|---|
| 安装与使用 | [安装与升级](docs/INSTALL.zh-CN.md) · [配置参数手册](docs/CONFIGURATION.zh-CN.md) · [用户操作与命令](docs/USER_GUIDE.zh-CN.md) · [故障排查](docs/TROUBLESHOOTING.zh-CN.md) |
| 系统设计 | [系统架构与模块职责](docs/ARCHITECTURE.zh-CN.md) · [事件协议与外部接口](docs/EVENTS.zh-CN.md) |
| 算法原理与安全 | [挤出力模型与学习](docs/FORCE_MODEL.zh-CN.md) · [首次堵头检测算法](docs/JAM_DETECTION.zh-CN.md) · [断料检测算法](docs/RUNOUT_DETECTION.zh-CN.md) · [浮空二次诊断](docs/DIAGNOSTIC.zh-CN.md) · [故障暂停、恢复与首层补偿](docs/RECOVERY.zh-CN.md) · [独立安全保护](docs/PROTECTION.zh-CN.md) |
| 质量验证 | [测试与实机验收](docs/TESTING.zh-CN.md) |

## 快速开始

需要兼容 Klipper/Kalico 源码及已标定 [load_cell_probe] 或 [load_cell]。安装前停止打印，备份现有 CFG、模型和 Z 账本。固件路径、更新及回滚见[安装手册](docs/INSTALL.zh-CN.md)。

```sh
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
```

未包含配置时添加 include；已有配置按需合并，勿覆盖机器 CFG。

```ini
[include filament_force.cfg]
```

```gcode
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
```

先监督健康打印，核实安全力、基准及已学习参考。自动诊断、自动恢复、首层补偿默认关闭，须逐项实机验收才启用。模块故障排除后用 FILAMENT_FORCE_RESUME，普通暂停用原生 RESUME。

## 验证与安全

整合版 v0.2 运行代码通过218项自动化测试（14组差分场景）。合成/模拟测试不证明真实传感器、加热器、伺服或Z运动安全。主机保护不能替代硬件联锁。除非另有说明，全部图为原理示意。

[示例配置](filament_force.cfg) · [更新记录](CHANGELOG.md) · [SVG 矢量源图](docs/media/README.md)
