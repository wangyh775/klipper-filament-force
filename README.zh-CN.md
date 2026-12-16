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
    <td width="50%" valign="top"><p><img src="docs/media/icons/model.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.zh-CN.md#速度分组学习与模型保存">自适应挤出力模型</a></strong></p><p>速度分组、滚动学习与模型持久化</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/jam.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.zh-CN.md">双策略堵头检测</a></strong></p><p>绝对力超限与自适应统计 HIGH</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/runout.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.zh-CN.md#统计-low">断料检测</a></strong></p><p>全局低力识别与主动耗材存在检查</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/diagnosis.svg" width="26" height="26" alt=""> <strong><a href="docs/DIAGNOSTIC.zh-CN.md">浮空二次诊断</a></strong></p><p>判断高阻力是否在浮空挤出时仍存在</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/recovery.svg" width="26" height="26" alt=""> <strong><a href="docs/Z_ADJUSTMENT.zh-CN.md">首层自动补偿</a></strong></p><p>打印前 N 层有限抬 Z、复检与偏移账本</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/protection.svg" width="26" height="26" alt=""> <strong><a href="docs/JAM_DETECTION.zh-CN.md#独立保护">独立安全保护</a></strong></p><p>采样健康、看门狗与坐标事务保护</p></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><img src="docs/media/icons/events.svg" width="26" height="26" alt=""> <strong><a href="docs/EVENTS.zh-CN.md">原生事件接口</a></strong></p><p>Moonraker 事件目录、可选转发与故障受力轨迹</p></td>
    <td width="50%" valign="top"><p><img src="docs/media/icons/status.svg" width="26" height="26" alt=""> <strong><a href="docs/USER_GUIDE.zh-CN.md">运行状态与日志</a></strong></p><p>模型查询、学习日志及诊断状态</p></td>
  </tr>
</table>

## 系统总体架构

![01 系统总体架构图：输入、检测、故障处理与外部接口](docs/media/zh-CN/01-system.svg)

绝对力与统计检测进入统一故障流程。前 N 层可先尝试在线补偿，后续故障暂停可按条件进行浮空诊断。事件转发独立于本地保护。 详见 [系统架构](docs/ARCHITECTURE.zh-CN.md)。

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
├── filament_force.cfg
├── filament_force_z_adjust.cfg
├── filament_force_diagnostic.cfg
├── filament_force_recording.cfg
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
    <td width="50%" valign="top"><p><strong>安装与使用</strong></p><ul><li><a href="docs/INSTALL.zh-CN.md">安装</a></li><li><a href="docs/CONFIGURATION.zh-CN.md">配置参考手册</a></li><li><a href="docs/USER_GUIDE.zh-CN.md">用户手册</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>系统与检测</strong></p><ul><li><a href="docs/ARCHITECTURE.zh-CN.md">系统架构</a></li><li><a href="docs/JAM_DETECTION.zh-CN.md">基础检测与首次堵头</a></li></ul></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><p><strong>补偿与诊断</strong></p><ul><li><a href="docs/Z_ADJUSTMENT.zh-CN.md">首层自动补偿</a></li><li><a href="docs/DIAGNOSTIC.zh-CN.md">二次浮空诊断</a></li></ul></td>
    <td width="50%" valign="top"><p><strong>集成与归档</strong></p><ul><li><a href="docs/EVENTS.zh-CN.md">事件协议</a></li><li><a href="CHANGELOG.md">版本与旧配置归档</a></li></ul></td>
  </tr>
</table>

## 快速开始

需要兼容的 Klipper/Kalico 和已标定的称重传感器。首次启用按下面顺序从基础监控开始。

确认生效的配置中有 `[virtual_sdcard]`，用于从上传的文件打印并向插件提供打印状态。默认故障动作还需要 `[pause_resume]` 提供暂停与恢复。已通过其他配置文件加载这些段时，沿用本机配置和宏。

### 1. 安装插件

在 Klippy 主机上的服务账号下运行：

```bash
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
```

如果源码在 `~/kalico`，请传入实际路径。安装器会将四个 CFG 覆盖复制到 `~/printer_data/config`，可用 `--config-dir` 更改路径。内容不同的旧文件先备份到该目录下的 `.filament-force-backup-*/`，扩展名为 `.bak`。重启前请从备份合并传感器、去皮参考值、模型开关和其他实机参数。

### 2. 加载基础配置

主文件必选，默认关闭学习、统计判堵、断料和模型持久化。按需取消下面的注释以启用在线 Z 补偿、浮空诊断或两者。诊断默认手动执行，自动恢复关闭。安装器不改 `printer.cfg`。请移除旧整套配置的引用，避免通配符意外启用可选段。

下方列出关键字段，保留文件中的其余参数。已有机器配置按实际情况合并，确保主段只定义一次。`sensor` 应与已标定的称重对象一致。

```ini
# filament_force.cfg
[filament_force]
sensor: load_cell_probe
extruder: extruder
continuous_detection: True
model_learning: False
sigma_jam: False
runout_detection: False
model_persistence: False
# oh_shit_force: <实机确认的正值，gf>
# tare_reference_g: <下一步测得的有符号力值>
```

在实际使用的 `printer.cfg` 中加入：

```ini
[include filament_force.cfg]
# [include filament_force_z_adjust.cfg]
# [include filament_force_diagnostic.cfg]
# [include filament_force_recording.cfg]
```

实验记录另需在第四个文件中设置 `enabled: True`。参见[原始数据与完整性检查](docs/RECORDING.md)。

空闲时重启 Klipper，打开控制台执行 `FILAMENT_FORCE_QUERY`，检查传感器就绪。待机时 `armed=no` 是正常状态。

### 3. 首次打印前完成实机标定

#### 3.1 确定绝对力堵头阈值（必需确认）

`oh_shit_force` 是相对去皮零点的绝对力阈值（gf，正值），基础配置下即使关闭统计检测也独立运行。默认 4000 gf 不是通用实机标定值。首次打印前，根据正常挤出力和机构、传感器允许的安全载荷确认阈值；可直接在 `[filament_force]` 中填写已验证的实机值。

如机构允许冷挤出高载荷，可在打印任务外、现场监督下使用现有标定命令。先确认耗材已正确装载、喷嘴浮空、整段挤出运动及其可能产生的载荷均在安全范围内。默认参数仅供参考；不能确认安全时采用手动设置，不执行冷挤出。

```gcode
FILAMENT_FORCE_CAL_OH_SHIT APPLY=0
```

该命令会关闭热端加热、等待温度下降并临时允许冷挤出，即使 `APPLY=0` 也会真实移动挤出机。默认 `MAX_TEMP=50`、`EXTRUDE=8` mm、`SPEED=2` mm/s、`MARGIN=0.5`。建议阈值 = 实测峰值 × MARGIN。现有标定算法仅在实测峰值及建议值均高于当前阈值时接受建议；否则报告实测峰值并保持原阈值不变。若实机适合更低的阈值，可根据报告的峰值与 MARGIN 计算，并在确认高于正常挤出力、低于允许的安全载荷后手动配置。将确认的正值写入 `filament_force.cfg` 的 `oh_shit_force`，保存并重启；若此前已通过 `SAVE_CONFIG` 将该参数保存到 `printer.cfg`，请修改实际生效的设置，避免重复定义。

若选择 `APPLY=1`（默认），命令会直接应用测得的有效建议并登记配置变更，可用 `SAVE_CONFIG` 保存；此时不要在 include 文件中重复定义该参数。已有经过验证的阈值不必重复冷挤出。重启后运行 `FILAMENT_FORCE_QUERY` 核对实际生效的 `oh_shit_force`。参数详见[配置参考](docs/CONFIGURATION.zh-CN.md#主动检查测试和标定)。

#### 3.2 标定热态空载参考力（必填）

**先完成这一步再启动打印。** `sensor=load_cell_probe:ready` 只说明传感器已就绪。示例中的 `tare_reference_g` 默认被注释，缺少它时打印会在去皮处中断。

1. 确认称重传感器已标定。让热端稳定在本次打印温度，保持目标温度大于 0 °C。热端须允许挤出，实测温度与目标温度相差不超过 10 °C。
2. 确认喷嘴浮空、挤出机构无残余负载且运动已停止。在打印任务外单独执行以下命令。

```gcode
FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1
```

3. `CHECK=1` 只显示读数，不写入配置。假设返回 `measured unloaded reference -23.450g (CHECK=1)`，在实际加载的 `filament_force.cfg` 的 `[filament_force]` 段取消该行注释，填入自己的实测值，保留正负号，去掉单位。

```ini
# 仅演示填写格式，请勿照抄数值
tare_reference_g: -23.450
```

4. 保存文件，在空闲时重启 Klipper。更改传感器安装、标定或打印工况后，重新核对参考力。

### 4. 在 PRINT_START 中为每次打印重新去皮

预检只临时订阅传感器，结束后在下一批数据到达时退订。请将 `FILAMENT_FORCE_TARE CONFIRM=1` 放在归位和床网探测结束、喷嘴抬起后，首次正向挤出前。去皮成功才启动持续监测和断流保护。`CHECK=1` 只测量。暂停和继续保留本次去皮，打印完成、取消或出错时自动停止，无需结束命令。

在 `PRINT_START` 的首次加热等待和运动前单独加入 `FILAMENT_FORCE_PREFLIGHT`。它等待新采样，断流会中止启动。保留下方热态去皮。Kalico 需要先知道总层数。预检可从 OrcaSlicer 的虚拟 SD 文件头读取总层数，其他格式请先发送 `SET_PRINT_STATS_INFO TOTAL_LAYER=<实际总层数>`。

参考力用于检查残余负载。每次打印都会重新采样，验证通过后将本次零点保存在内存中。在现有启动宏中，等热端温度就绪、最后一次接触探测完成且喷嘴已移至浮空位置后，在擦嘴线等首次正向挤出前加入以下两行。

```gcode
M400
FILAMENT_FORCE_TARE CONFIRM=1
```

成功时控制台显示 `software tare locked`。若报错，查看[去皮排查表](docs/USER_GUIDE.zh-CN.md#tare-errors)。

### 5. 试打一件并查看结果

#### 在 OrcaSlicer 中上报层号

基础版关闭学习。启用学习后，默认从第 2 层开始。缺少层号时，学习窗口不会累积。在当前打印机预设的 **机器 G-code → 换层 G-code**（`layer_change_gcode`）中加入以下一行，保留已有的换层动作。如果已有宏每层都上报从 1 开始的层号，跳过这一步。

```gcode
SET_PRINT_STATS_INFO CURRENT_LAYER={layer_num + 1}
```

不要在指令前加 `;`，否则它只是一行注释。保留起始 G-code 中的 `PRINT_START` 调用，去皮由该宏执行一次。

保存预设并重新切片。打开旧 3MF 工程时，先确认工程使用了更新后的预设。检查导出的 G-code，前两次换层处应分别出现 `SET_PRINT_STATS_INFO CURRENT_LAYER=1` 和 `SET_PRINT_STATS_INFO CURRENT_LAYER=2`，每层一次。其他切片器请使用各自的层号变量。

#### 试打验证

上传重新切片的短测试件并从文件启动打印。现场在控制台执行 `PAUSE`，确认任务进入暂停，再执行 `RESUME`，确认机器返回保存的位置并继续打印。

在试打中执行 `FILAMENT_FORCE_QUERY`，检查布防、速度组窗口数及模型状态。需要看详细窗口时用 `FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0`。

遇到插件故障暂停时先排除送料或采样问题，再用 `FILAMENT_FORCE_RESUME`。普通暂停使用 `RESUME`。需要配置首层补偿、浮空诊断或换刀时，按[用户手册](docs/USER_GUIDE.zh-CN.md)的场景步骤继续设置。

---

<p align="center">
  <a href="LICENSE">许可证</a> · <a href="CHANGELOG.md">版本归档</a> · <a href="https://github.com/wangyh775/klipper-filament-force/issues">Issues</a>
</p>
