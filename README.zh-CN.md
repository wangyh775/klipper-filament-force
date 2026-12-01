<p align="center"><img src="docs/media/logo.svg" width="108" alt="filament_force"></p>

# filament_force

简体中文 | [English](README.md)

基于热端称重传感器的 Klipper/Kalico 挤出力监控插件。并行检查绝对力超限、统计高力和低力断料，并按配置提供前 N 层在线 Z 补偿、暂停后浮空诊断及有限恢复。

## 快速开始

1. 使用兼容的 Klippy/Kalico 和已经标定的称重传感器，按[安装与升级](docs/INSTALL.zh-CN.md)安装插件。
2. 先按[配置参考](docs/CONFIGURATION.zh-CN.md)启用基础段，确认本机的传感器对象并配置热态去皮。
3. 按[用户手册](docs/USER_GUIDE.zh-CN.md)通过健康打印验证窗口和模型，再按需开启高级功能。

## 文档导航

### 原理

- [系统架构](docs/ARCHITECTURE.zh-CN.md)
- [基础检测与首次堵头](docs/JAM_DETECTION.zh-CN.md)
- [首层自动补偿](docs/Z_ADJUSTMENT.zh-CN.md)
- [二次浮空诊断](docs/DIAGNOSTIC.zh-CN.md)

### 使用与集成

- [安装与升级](docs/INSTALL.zh-CN.md)
- [配置参考手册](docs/CONFIGURATION.zh-CN.md)
- [用户手册](docs/USER_GUIDE.zh-CN.md)
- [事件协议](docs/EVENTS.zh-CN.md)

许可证 · [GPL-3.0-or-later](LICENSE)
