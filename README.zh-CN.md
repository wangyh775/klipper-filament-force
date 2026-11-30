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
    <td width="50%" valign="top"><p><img src="docs/media/icons/recovery.svg" width="26" height="26" alt=""> <strong><a href="docs/RECOVERY.zh-CN.md">故障恢复</a></strong></p><p>独立暂停/恢复、有限重试与前 N 层在线 Z 补偿</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/protection.svg" width="26" height="26" alt=""> <strong><a href="docs/PROTECTION.zh-CN.md">独立安全保护</a></strong></p><p>采样健康、看门狗与坐标事务保护</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/events.svg" width="26" height="26" alt=""> <strong><a href="docs/EVENTS.zh-CN.md">原生事件接口</a></strong></p><p>Moonraker 事件目录、可选转发与故障受力轨迹</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/status.svg" width="26" height="26" alt=""> <strong><a href="docs/USER_GUIDE.zh-CN.md">运行状态与日志</a></strong></p><p>模型查询、学习日志及诊断状态</p></td>
  </tr>
</table>

## 系统总体架构

![01 系统总体架构图：输入、检测、故障处理与外部接口](docs/media/zh-CN/01-system.svg)

绝对力与统计检测路径汇入统一故障生命周期；事件转发独立于本地保护。 详见 [系统架构](docs/ARCHITECTURE.zh-CN.md)。

## 项目结构

```text
.
├── src/
│   ├── filament_force/            # Klippy 运行时核心包
│   │   ├── signal_core.py         # 受力采样、基准与特征
│   │   ├── force_model.py         # 按工具及速度分组的学习模型
│   │   ├── detection_pipeline.py  # 统计评分与检测协调
│   │   ├── fault_controller.py    # 故障暂停与动作生命周期
│   │   ├── diagnostic_controller.py
│   │   ├── recovery_controller.py
│   │   ├── protection_controller.py
│   │   └── ...                   # 策略、状态、持久化及辅助模块
│   └── filament_force_events.py  # 可选 Moonraker 事件组件
├── filament_force.cfg            # Klipper 示例配置与动作钩子
├── install.py                    # 安装器
├── install.sh                    # Shell 安装入口
├── docs/
│   ├── ARCHITECTURE.md
│   ├── ARCHITECTURE.zh-CN.md
│   ├── CONFIGURATION.md
│   ├── CONFIGURATION.zh-CN.md
│   ├── ...                       # 其他双语诊断、恢复与用户手册
│   ├── examples/                 # 事件载荷示例
│   └── media/
│       ├── en/                   # 英文 SVG 图
│       ├── zh-CN/                # 中文 SVG 图
│       └── icons/
├── tests/                        # 单元、集成与故障注入测试
├── .github/workflows/            # CI 工作流
├── pyproject.toml
├── uv.lock
├── CHANGELOG.md
├── README.md
├── README.zh-CN.md
└── LICENSE
```

Klippy 核心包负责本地采集、检测、保护与恢复；Moonraker 组件仅提供可选事件桥接，不是本地故障处理的运行依赖。配置示例位于仓库根目录，中英文算法、操作及集成手册位于 `docs/`。

## 文档导航

<table>
  <tr>
    <td width="50%" valign="top"><p><strong>安装与使用</strong></p><ul><li><a href="docs/INSTALL.zh-CN.md">安装与升级</a></li><li><a href="docs/CONFIGURATION.zh-CN.md">配置参数手册</a></li><li><a href="docs/USER_GUIDE.zh-CN.md">用户操作与命令</a></li><li><a href="docs/TROUBLESHOOTING.zh-CN.md">故障排查</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>检测算法</strong></p><ul><li><a href="docs/FORCE_MODEL.zh-CN.md">挤出力模型与学习</a></li><li><a href="docs/JAM_DETECTION.zh-CN.md">首次堵头检测</a></li><li><a href="docs/RUNOUT_DETECTION.zh-CN.md">断料检测</a></li></ul></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><strong>诊断与恢复</strong></p><ul><li><a href="docs/DIAGNOSTIC.zh-CN.md">浮空二次诊断</a></li><li><a href="docs/RECOVERY.zh-CN.md">故障恢复与前 N 层在线补偿</a></li><li><a href="docs/PROTECTION.zh-CN.md">独立安全保护</a></li></ul></td>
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

**2. 配置**

安装器在交互模式下可以询问是否将 `filament_force.cfg` 复制到 `~/printer_data/config/`。如果没有选择复制，或安装过程为非交互模式，请手动复制示例文件（若打印机使用其他配置目录，请替换路径）：

```bash
mkdir -p ~/printer_data/config
cp -n ./filament_force.cfg ~/printer_data/config/filament_force.cfg
```

`cp -n` 不会覆盖已有文件。检查复制后的 `filament_force.cfg`，尤其是 `sensor` 对象及机器相关参数。如果现有配置已经包含 `[filament_force]`，应合并所需参数，不要重复定义配置段。在实际使用的 `printer.cfg` 中加入：

```ini
[include filament_force.cfg]
```

先在目标打印温度、喷嘴浮空且挤出机构卸载时执行 `FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1`，把有符号读数填入 `tare_reference_g`。在 `PRINT_START` 完成最后一次接触式探测并移至浮空位置后、首次正向挤出前，调用 `FILAMENT_FORCE_TARE CONFIRM=1`。每次打印重新采样。见[热态去皮](docs/CONFIGURATION.zh-CN.md#热态去皮)。

示例配置文件还提供两个可选的弱定义执行钩子。某个宏段不定义或保持注释，就使用该动作的原生默认实现。只有需要将模块的故障暂停/恢复适配到机器专用宏时，才需要定义：

```ini
[gcode_macro FILAMENT_FORCE_PAUSE_ACTION]
gcode:
    PAUSE

[gcode_macro FILAMENT_FORCE_RESUME_ACTION]
gcode:
    RESUME {("VELOCITY=" ~ params.VELOCITY) if "VELOCITY" in params else ""}
```

- `FILAMENT_FORCE_PAUSE_ACTION` 是模块请求故障暂停时调用的底层执行动作。示例委托给原生 `PAUSE`；模块随后会检查打印机是否确实进入暂停状态，确认后才记录暂停所有权。宏可读取传入的 `REASON`，用于按故障类型分支或记录日志。
- `FILAMENT_FORCE_RESUME_ACTION` 是模块故障恢复路径调用的底层执行动作。它接收 `MODE`、`REASON` 和可选的 `VELOCITY`；示例仅在传入速度时转发该参数，然后调用原生 `RESUME`。
- 保留 `FILAMENT_FORCE_PAUSE` 和 `FILAMENT_FORCE_RESUME` 作为模块生命周期入口。不要在对应的 `*_ACTION` 钩子中递归调用生命周期命令；尤其是 `FILAMENT_FORCE_RESUME_ACTION` 应调用真正的底层恢复路径，而不是再次调用 `FILAMENT_FORCE_RESUME`。
- 如果没有定义 `FILAMENT_FORCE_RESUME_ACTION`，默认恢复动作会优先执行已配置的 `resume_gcode` 模板，否则调用原生 `RESUME`。一旦定义自定义 `FILAMENT_FORCE_RESUME_ACTION`，它就替代默认实现，`resume_gcode` 不会再被自动执行；如果仍需要机器专用的恢复宏，应在自定义动作中显式调用。

两个钩子彼此独立：可以只自定义暂停、只自定义恢复、同时自定义，或都不定义。完成机器专用运动路径和安全条件验证前，保持二次诊断、自动恢复及前 N 层在线 Z 补偿关闭。

**3. 检查运行状态**

```gcode
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
```

先进行监督健康打印，核实标定、基准、安全力阈值及模型学习状态。自动诊断、恢复、前 N 层在线 Z 补偿默认关闭，完成实机验收后再启用。模块故障排除后使用 FILAMENT_FORCE_RESUME，普通暂停使用原生 RESUME。

---

<p align="center">
  <a href="LICENSE">许可证</a> · <a href="CHANGELOG.md">更新记录</a> · <a href="https://github.com/wangyh775/klipper-filament-force/issues">Issues</a> · <a href="docs/media/README.md">SVG 源图</a>
</p>
