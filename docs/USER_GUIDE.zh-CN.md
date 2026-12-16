# 用户手册

简体中文 | [English](USER_GUIDE.md) · [首页](../README.zh-CN.md) · [配置参考手册](CONFIGURATION.zh-CN.md)

本手册从首次安装后的基础配置开始，说明怎样接入打印 G-code、判断监控是否生效、处理一次故障，以及怎样逐项开启首层补偿或二次浮空诊断。

![从配置基础监控、测去皮到监督试打与可选功能](media/zh-CN/first-print-setup.svg)

## 它有什么用

插件用称重传感器测量挤出机构的负载。打印中检查两类堵头证据：绝对力是否持续超限，以及相近进给速度下的受力是否连续偏高。持续低力用于发现断料或送料丢失。确认异常后可以请求暂停，避免整件继续在异常送料状态下打印。

基础检测使用已经标定的称重数据和打印时的实际进给窗口。统计判定会从健康打印里学习参考。可选的**首层动态补偿**在前几层尝试有限抬 Z。可选的**二次浮空诊断**在已暂停且确认间隙后，用一段有限挤出复查高阻力。自动恢复有独立开关和运行门控。想理解判据可阅读[基础检测与首次堵头](JAM_DETECTION.zh-CN.md)。

## 第一次配置

1. 完成[安装](INSTALL.zh-CN.md)，确认实际 Klipper/Kalico 源码路径与配置目录。
2. 找到已标定称重对象和常用挤出机。单挤出机通常是 `load_cell_probe` 和 `extruder`，实际以本机段名为准。
3. 首次使用先加载基础段。安装器复制基础配置，下面仅列出关键字段。已有 CFG 中合并同一段，已有的传感器、宏和机台标定值按实际配置保留。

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
model_profile: default
# tare_reference_g: <下面测得的有符号参考力>
```

在生效的 `printer.cfg` 添加：

```ini
[include filament_force.cfg]
```

待机时重启 Klipper，在 Mainsail 或 Fluidd 控制台执行 `FILAMENT_FORCE_QUERY`。传感器应显示就绪。此时尚未开始打印，`armed=no` 是正常的。全部参数和默认值见[配置参考手册](CONFIGURATION.zh-CN.md#filament_force)。

首次打印前还须按[快速开始第 3.1 步](../README.zh-CN.md#快速开始)确认 `oh_shit_force` 实机阈值，不能将默认 4000 gf 视为通用标定值。

## 热态去皮与打印 G-code

### 测一次参考值

将热端稳定在实际打印温度。确认喷嘴与热床、打印件有间隙，挤出机构未承受外部负载，且所有运动已经结束。运行：

```gcode
FILAMENT_FORCE_TARE CONFIRM=1 CHECK=1
```

`CHECK=1` 返回当前实测的参考力。将读数连同正负号写入 `tare_reference_g`，保存 CFG 并重启 Klipper。更改称重布置、标定或打印工况后，重新确认是否要使用新的参考与模型标识。

### 每次打印建立本次去皮

预检只临时订阅传感器，结束后在下一批数据到达时退订。请将 `FILAMENT_FORCE_TARE CONFIRM=1` 放在归位和床网探测结束、喷嘴抬起后，首次正向挤出前。去皮成功才启动持续监测和断流保护。`CHECK=1` 只测量。暂停和继续保留本次去皮，打印完成、取消或出错时自动停止，无需结束命令。

在 `PRINT_START` 的首次加热等待和运动前单独加入 `FILAMENT_FORCE_PREFLIGHT`。它等待新采样，断流会中止启动。保留下方热态去皮。Kalico 需要先知道总层数。预检可从 OrcaSlicer 的虚拟 SD 文件头读取总层数，其他格式请先发送 `SET_PRINT_STATS_INFO TOTAL_LAYER=<实际总层数>`。

打开切片器实际调用的 `PRINT_START`，或机器负责打印启动的宏。把以下两行放在最后一次接触式探测和已确认的浮空移动之后、擦嘴线或其他首次正向 E 动作之前。

```gcode
M400
FILAMENT_FORCE_TARE CONFIRM=1
```

放置顺序是 **热端温度就绪 → 完成归位和最后一次接触探测 → 喷嘴移到确认有间隙的位置 → 热态去皮 → 开始正向挤出**。沿用本机已有的升温、归位、清洁和探测步骤。上面两行负责等运动结束并锁定本次打印的去皮，浮空位置由机台自己的宏确定。

确保切片器在换层时向 Klipper 上报从 `1` 开始的实际层号。若机器已有 `SET_PRINT_STATS_INFO`，先核对它更新的层号。自行设置时用切片器适用的变量替换以下占位符：

```gcode
SET_PRINT_STATS_INFO CURRENT_LAYER=<本层的 1 基层号>
```

基础版关闭学习、统计堵头及断料判断，窗口计数保持为零。启用学习后默认从第 2 层接纳学习窗口。启用前 N 层在线补偿时，层号也会参与补偿资格判断。

## 监督首件打印，查看是否在学习

用正常材料和打印参数，从上传的文件启动一个能覆盖常用耗材进给速度的短测试件。现场执行 `PAUSE`，确认任务进入暂停，再执行 `RESUME`，确认机器回到保存的位置继续打印。打印中再次查询：

```gcode
FILAMENT_FORCE_QUERY
```

| 看什么 | 怎么判断 |
|---|---|
| 传感器与布防 | `sensor=…:ready` 表示能使用传感器。实际打印且已取得有效去皮时，检查 `armed=yes`。 |
| 学习窗口 | 观察当前 E 轴速度组的窗口数。用正常打印累积有效窗口，并检查切片层号是否到达 `learn_from_layer`。 |
| 模型读回 | 重启后读取的旧模型会等待新窗口验证。刚读回时出现待验证状态属于正常流程。 |
| 保存与故障 | 查看模型保存状态、保护故障及最后故障来源。出现错误时先保留日志和当前模型。 |

只在需要排查窗口细节时临时打开日志，结束后关闭：

```gcode
FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0
FILAMENT_FORCE_QUERY
FILAMENT_FORCE_SET DEBUG_LOG=0
```

`FILAMENT_FORCE_SET` 修改运行值。要在重启后保留调参，把确认过的值写回 CFG。要区分不同材料、喷嘴或工艺，可设置独立 `model_profile`。清空当前工具模型的 `FILAMENT_FORCE_RESET` 适合已确认参考失效的情况，操作后要重新去皮并学习。

## 怎样处理一次故障

| 场景 | 操作 |
|---|---|
| 普通暂停 | 处理完成后从机台原生 `RESUME` 恢复。 |
| 插件报告堵头或断料并确认暂停 | 查看 `FILAMENT_FORCE_QUERY`，等待自动恢复结束并排除故障。若仍暂停，点击界面上的继续打印或执行 `RESUME`。原有的 `FILAMENT_FORCE_RESUME` 仍可用。两种入口都会在恢复运动前检查本次打印的去皮基准、当前工具和采样时效。 |
| 希望由插件接管一次人工故障暂停 | 在正常打印、当前没有待处理故障时用 `FILAMENT_FORCE_PAUSE`，随后使用插件的故障恢复命令。 |
| Z 账本提示需要人工核对 | 在机器空闲时先实测并核对坐标与偏移，再用 `FILAMENT_FORCE_Z_ACK CONFIRM=1` 确认。 |

常用命令的完整语法、可选参数和宏接口见[命令参考](CONFIGURATION.zh-CN.md#命令参考)。

## 逐项开启可选功能

### 首层动态补偿

先确认切片层号从 1 开始、Z 已归位，以及正向补偿确实增大喷嘴与打印面的距离。准备好适合本机的层数、单次步长与累计上限，再加 `[filament_force_z_adjust]`。加入段就启用。下面展示固定步长的写法，数值需要按本机确认。

```ini
[filament_force_z_adjust]
z_adjust_first_layers: 1
z_adjust_statistical_strategy: fixed
first_layer_z_max_height: 0.60
first_layer_z_step: 0.05
first_layer_z_max_total: 0.15
first_layer_z_max_adjustments: 3
```

`first_layer_z_max_height` 约束触发时报告的 G-code Z 坐标。步长和累计上限约束插件施加的偏移量。使用 `force_error` 时还需填写实测力与间隙斜率。详见[首层自动补偿](Z_ADJUSTMENT.zh-CN.md)。

### 手动浮空诊断，再考虑自动诊断

基于本机废料路径和热端负载，确定安全停车位置以及整段 G1 可执行的挤出距离。添加 `[filament_force_diagnostic]`、填好经过验证的 `extrusion_distance`，先用 `auto: False` 和 `auto_resume_enabled: False`。

当插件已经确认堵头暂停，而且喷嘴已安全停靠、浮空、队列排空后，可在控制台手动执行：

```gcode
FILAMENT_FORCE_DIAGNOSE CLEARANCE=1
```

先看结果，再决定排故或人工恢复。若要自动发起诊断，设置 `auto: True`，并在机台验证过的 `FILAMENT_FORCE_JAM_ACTION` 中完成停车、等待 `M400` 和实际间隙确认后调用 `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`。若还需要自动续打，再单独评估 `auto_resume_enabled` 与本机恢复宏。中途出现高力时，排队的诊断 G1 仍可能继续执行，所以距离要按整段运动评估。见[二次浮空诊断](DIAGNOSTIC.zh-CN.md)。

### 换刀和主动耗材检查

机台执行换刀前用 `FILAMENT_FORCE_SUPPRESS_BEGIN` 包住运动，工具成功拾取后用 `FILAMENT_FORCE_SUPPRESS_END TOOL=<工具号>` 恢复监控。空停靠后省略 `TOOL`。换刀完成后为当前工具建立有效去皮。

有疑问时可现场使用 `FILAMENT_FORCE_CHECK_SPIKE` 执行一次回抽、复进并观察力变化。该命令会移动 E 轴，测试前检查温度、喷嘴间隙和出料路径。宏读取结果要放在**后续宏**，因为当前宏会提前渲染整段模板。

## 常见问题

| 现象 | 从哪里查 |
|---|---|
| 命令未知或启动失败 | 核对实际 include、配置段和 Klippy 日志；界面状态异常时再对照 Moonraker 日志。 |
| 打印时没布防 | 检查传感器状态、有效去皮、打印状态、监控开关和换刀抑制是否结束。 |
| 模型迟迟不成熟 | 检查切片层号、速度组、每窗进给量与样本质量。先覆盖足够的健康打印窗口。 |
| 反复误判 | 保留故障来源和受力窗口，排查送料、温度、PA、流量与速度组，再调参数。 |
| 拒绝浮空诊断 | 检查插件是否拥有暂停、工具与温度是否匹配、浮空间隙、距离和是否已用过该次诊断。 |
| 浮空通过却保持暂停 | 检查自动恢复授权、层号、可信速度参考、恢复动作、尝试预算与 Z 账本。 |
| Z 补偿未触发 | 核对归位、当前层号、触发高度、预算、冷却间隔及实际运动限位。 |
| 远程事件缺失 | 先查看本地 `filament_force.events`，再检查订阅、保留队列和消费端去重。[事件协议](EVENTS.zh-CN.md)说明可见范围。 |

## 高级标定与误判处理

冷挤出标定属于可选的高载荷操作。只有确认挤出机构、耗材和称重传感器可承受且现场监督时使用。先处理真实堵塞或采样异常，再决定是否重学或改变力阈值。见[标定命令与参数](CONFIGURATION.zh-CN.md#主动检查测试和标定)。

<a id="tare-errors"></a>

## 去皮报错排查

| 控制台提示 | 处理方法 |
|---|---|
| `configure tare_reference_g from a known unloaded hot CHECK=1` | 插件在采样前发现缺少参考力。按[快速开始第 3 步](../README.zh-CN.md#快速开始)测量并填写参考力。已填写时检查文件是否被引用、行首是否仍有 `#`、保存后是否重启。 |
| `wait for stable printing temperature` | 两种去皮命令都检查温度。确认目标温度大于 0 °C，热端允许挤出，温差在 ±10 °C 内。关闭加热后即使仍有余温也无法通过。 |
| `unstable or incomplete tare samples` | 等运动和振动停止，检查称重数据是否连续、采样极差是否超过 `baseline_max_span_g`。 |
| `force outside the calibrated unloaded tare range` | 检查喷嘴接触、耗材残余压力和传感器安装。确认卸载后再复测参考力，避免把持续受力当作零点。 |

`tare_reference_tolerance_g` 限制本次均值与参考力之间的偏差，`baseline_max_span_g` 限制同一采样窗口内的最大值与最小值之差。稳定的外力也可能通过极差检查，因此两项都要核对。

## 前 3 层误报后的人工恢复

仅在插件因堵头暂停、已知层号且确认出料正常时，逐条执行下列命令。第一条不会移动机器。

```gcode
FILAMENT_FORCE_IGNORE_JAM UNTIL_LAYER=1
RESUME
```

仅在确认出料正常且有人看护时使用。上例仅豁免第 1 层，第 2 层恢复原检测设置。UNTIL_LAYER 可选 1 至 3，包含指定层。设为 3 时，第 4 层恢复。仅影响当前任务、当前工具。豁免期间绝对力和统计判堵全部停用，持续超限也不会触发堵头暂停。传感器保护及断料设置不变。

模型学习和已有模型验证按原配置运行。若 model_learning=True 且 learn_from_layer=2，第 1 层不学习，从第 2 层起符合条件的窗口可用于学习，即使该层仍在豁免范围内。请确保切片文件持续上报正确层号。若层号停留在旧值，请执行 FILAMENT_FORCE_IGNORE_JAM UNTIL_LAYER=0 取消。层号丢失、回退或任务结束时清除豁免。FILAMENT_FORCE_QUERY 显示 ignore_jam_until_layer。
