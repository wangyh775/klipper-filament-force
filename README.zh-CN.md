<p align="center">
  <img src="docs/media/logo.svg" width="108" alt="filament_force">
</p>
<h1 align="center">filament_force</h1>
<p align="center"><strong>基于称重传感器的 FDM 挤出异常检测与恢复框架</strong></p>
<p align="center">Klipper · Kalico · Moonraker</p>
<p align="center">
  <a href="https://github.com/wangyh775/klipper-filament-force/actions/workflows/test.yml"><img src="https://github.com/wangyh775/klipper-filament-force/actions/workflows/test.yml/badge.svg?branch=main" alt="CI (main)"></a>
  &nbsp; <a href="LICENSE">GPL-3.0-or-later</a>
</p>
<p align="center"><strong>简体中文</strong> · <a href="README.md">English</a></p>

运行于 Klippy，无需重新编译 MCU 或部署外部监控服务。通过可选 Moonraker 事件转发对接外部消费端，本地保护与外部系统解耦。

## 核心功能

<table>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/model.svg" width="26" height="26" alt=""> <strong><a href="docs/FORCE_MODEL.zh-CN.md">自适应挤出力模型</a></strong></p><p>速度分组、滚动学习与模型持久化</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/jam.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.zh-CN.md">双策略堵头检测</a></strong></p><p>绝对力超限与自适应统计 HIGH</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/runout.svg" width="26" height="26" alt=""> <strong><a href="docs/RUNOUT_DETECTION.zh-CN.md">断料检测</a></strong></p><p>全局低力识别与主动耗材存在检查</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/diagnosis.svg" width="26" height="26" alt=""> <strong><a href="docs/DIAGNOSTIC.zh-CN.md">浮空二次诊断</a></strong></p><p>判断高阻力是否在浮空挤出时仍存在</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/recovery.svg" width="26" height="26" alt=""> <strong><a href="docs/RECOVERY.zh-CN.md">故障恢复</a></strong></p><p>独立暂停/恢复、有限重试与首层 Z 补偿</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/protection.svg" width="26" height="26" alt=""> <strong><a href="docs/PROTECTION.zh-CN.md">独立安全保护</a></strong></p><p>采样健康、看门狗与坐标事务保护</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/events.svg" width="26" height="26" alt=""> <strong><a href="docs/EVENTS.zh-CN.md">原生事件接口</a></strong></p><p>可选 Moonraker 转发与故障受力轨迹</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/status.svg" width="26" height="26" alt=""> <strong><a href="docs/USER_GUIDE.zh-CN.md">运行状态与日志</a></strong></p><p>模型查询、学习日志及诊断状态</p></td>
  </tr>
</table>

## 系统总体架构

![01 系统总体架构图：输入、检测、故障处理与外部接口](docs/media/zh-CN/01-system.svg)

绝对力与统计检测路径汇入统一故障生命周期；事件转发独立于本地保护。 详见 [系统架构](docs/ARCHITECTURE.zh-CN.md)。

## 文档导航

<table>
  <tr>
    <td width="50%" valign="top"><p><strong>安装与使用</strong></p><ul><li><a href="docs/INSTALL.zh-CN.md">安装与升级</a></li><li><a href="docs/CONFIGURATION.zh-CN.md">配置参数手册</a></li><li><a href="docs/USER_GUIDE.zh-CN.md">用户操作与命令</a></li><li><a href="docs/TROUBLESHOOTING.zh-CN.md">故障排查</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>检测算法</strong></p><ul><li><a href="docs/ALGORITHM.zh-CN.md"><strong>完整算法原理</strong></a></li><li><a href="docs/FORCE_MODEL.zh-CN.md">挤出力模型与学习</a></li><li><a href="docs/JAM_DETECTION.zh-CN.md">首次堵头检测</a></li><li><a href="docs/RUNOUT_DETECTION.zh-CN.md">断料检测</a></li></ul></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><strong>诊断与恢复</strong></p><ul><li><a href="docs/DIAGNOSTIC.zh-CN.md">浮空二次诊断</a></li><li><a href="docs/RECOVERY.zh-CN.md">故障恢复与首层补偿</a></li><li><a href="docs/PROTECTION.zh-CN.md">独立安全保护</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>开发与集成</strong></p><ul><li><a href="docs/ARCHITECTURE.zh-CN.md">系统架构</a></li><li><a href="docs/EVENTS.zh-CN.md">事件协议与外部接口</a></li><li><a href="docs/TESTING.zh-CN.md">测试与实机验收</a></li></ul></td>
  </tr>
</table>

## 快速开始

需要兼容的 Klipper/Kalico 源码及已标定的 `[load_cell_probe]` 或 `[load_cell]`。安装前停止打印并备份机器配置、模型及 Z 事务账本。

**1. 安装插件**

```bash
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
```

如果固件源码位于其他目录，请替换路径。详见 [安装与升级](docs/INSTALL.zh-CN.md)。

**2. 添加配置**

在 printer.cfg 中添加尚未包含的配置段；仅按需合并 [示例 CFG](filament_force.cfg)，勿覆盖现有机器配置。

```ini
[include filament_force.cfg]
```

**3. 检查运行状态**

```gcode
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
```

先进行监督健康打印，核实标定、基准、安全力阈值及模型学习状态。自动诊断、恢复、首层 Z 补偿默认关闭，完成实机验收后再启用。模块故障排除后使用 FILAMENT_FORCE_RESUME，普通暂停使用原生 RESUME。

---

<p align="center">
  <a href="LICENSE">许可证</a> · <a href="CHANGELOG.md">更新记录</a> · <a href="https://github.com/wangyh775/klipper-filament-force/issues">Issues</a> · <a href="docs/media/README.md">SVG 源图</a>
</p>
