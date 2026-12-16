# 原始力实验记录 / Research recording

保留主配置，在 `printer.cfg` 增加 `[include filament_force_recording.cfg]`，将第四个文件的 `enabled` 改为 `True`。安装脚本会备份并覆盖四份文件，升级时先合并旧标定与学习开关。只安装或添加 include 时默认关闭。记录与判堵、模型学习、模型保存分别控制。

```ini
[filament_force_recording]
enabled: True
mode: printing, extruding, learning, manual
directory: ~/printer_data/filament_force_data
flush_interval: 5.0
max_storage_gb: 5.0
material: PEEK
# chamber_sensor: temperature_sensor chamber_average
```

## 模式与实验边界

四个模式可同时启用，按并集写一份数据。实验建议保留 printing。实际标签由原始力、运动和学习表关联得到。

| 模式 | 采集范围 |
|---|---|
| printing | Kalico 报告任务启动至完成、取消或报错，包括加热、暂停和恢复。保留订阅收到的全部可解析样本，含未通过新鲜度检查的点。 |
| extruding | 任务中按相邻批次末尾的历史 E 位置差筛选净正向进给批次。首批使用批内首末点。短回抽和正向运动可能相互抵消，不适合完整性分析。 |
| learning | 任务中仅选实际进入速度组或全局断料历史的窗口内的样本。要求已启用学习且满足原有条件。只开此模式时，未完成的窗口不保存。 |
| manual | 可手动开启独立实验。自动任务内 START 标记手动区间并保留该区间全部样本，STOP 结束标记，其他模式继续运行。自动任务开始前已开启的独立会话会单独结档。 |

```gcode
FILAMENT_FORCE_RECORD ACTION=START
FILAMENT_FORCE_RECORD ACTION=STATUS
FILAMENT_FORCE_RECORD ACTION=STOP
```

上述命令不执行运动或加热。STATUS 及 Moonraker 的 `filament_force.recording` 提供路径、计数和错误。自动模式依赖 Kalico 的 print_stats 事件。每个目录独立，名称使用 UTC 时间和随机后缀。

## 数据字典

| 文件 | 内容与对齐方式 |
|---|---|
| force.csv | time_s 为驱动提供的 MCU 打印时间，单位秒。force_g 为标定后的有符号 gf，adc_counts 是通道计数和，tare_counts 是传感器去皮计数。channels_json 依次保存各通道的力和计数。force_ref_g 是插件锁定的基准，delta_g 为有符号差值。fresh 表示通过采样健康检查，window_id 仅标记进入检测窗口的点。 |
| batches.csv | 用 batch 关联原始批次、主机单调时间、行数和驱动上报的 errors、overflows。保留原值，不假设计数器是逐批增量。 |
| motion.csv | 每批一个快照。e_time_s 与 time_s 同一时钟，E 位置来自 find_past_position。e_mm_s 是批次间的净平均，flow_mm3_s 是该速度乘配置丝材截面积得到的理论进料体积流量。XYZ、运动速度及温度是主机读取的状态，可能缓存。print_time_s 为读取时刻的估计打印时间，host_s 为主机单调时间。缺少对象时留空。 |
| learning.csv | 用 window_id 关联完成且进入统计策略的窗口，含挤出速度、窗口力、更新前均值和标准差、两类实际接纳标志、原因、统计跳闸和豁免状态。未完成、质量不合格或单独恢复验证的窗口可能没有对应行。 |
| events.jsonl | 手动标记、采样缺口、异常行和运动读取错误。启用主配置 event_enabled 时还包含插件发布的故障事件。 |
| metadata.json | 记录时间、任务名、材料标签、标定、主要模型参数、源码内容哈希、采样率、写入和异常计数。closed 表示写入线程正常结档，不能单独证明无丢样。 |

## 完整性检查

```sh
python3 check_recording.py ~/printer_data/filament_force_data/<session>
```

用实际目录名替换尖括号部分。请等待结档后执行。脚本逐行读取全程记录，按 (N−1)/(最后时间−最早时间) 计算实测 Hz。返回非零表示需要复查，包含接收与写入行数不符、驱动异常、缺 ADC、队列丢失、时间倒退或重复、间隔超过标称周期 1.5 倍、平均频率相差超过 1% 等。1% 与 1.5 倍是筛查阈值。过滤模式会主动舍弃样本，不能按全程记录验收。nonfresh_rows 单独列出，分析时检查其时效。对照 duration_s 与 span_s 排查首尾断流。

660 SPS 是 ADS1220 的标称速率。插件不降采样、不插值，记录 LoadCell 发布的原始计数及时间戳，没有独立 ADC 序号。无法证明驱动上游、首尾或掉电前没有丢样。运动和温度不具备相同采样率。对照实际驱动设置和独立实验时间检查后再用于论文。

后台写盘使用 128 条消息的有界队列，满时丢弃新消息并计数。过滤模式最多等待 100000 行学习判定。容量软上限按十进制 GB 计算目录总量，每次刷盘时检查。超限或写入失败停止记录，保留已有文件，不改变打印保护。刷盘周期内发生异常断电可能丢失尾部数据。

## English quick reference

Include the fourth file after the base configuration and set enabled to True. All four modes can be combined without duplicating rows. For full raw capture use printing, or START and STOP during standalone manual experiments. Extruding selects net-forward batches. Learning selects samples in windows admitted to either history. These filters alone cannot represent a continuous stream. STOP during an automatic job ends only the manual interval. STATUS reports the session path.

Join force.csv to motion.csv and batches.csv by batch, and to learning.csv by window_id. Signed forces use gf. The sensor clock is in seconds, separate from the host monotonic clock. E velocity and volumetric feed are batch estimates. XYZ and temperatures may be cached. Missing values stay empty. The configured ADC rate applies only to force samples.

Run the checker above on a closed full session. Review the returned issues, nonfresh samples, raw driver flags and the span against experiment duration. A clean check cannot certify upstream ADC delivery. The bounded background queue reports drops and storage errors. The soft quota stops capture without deleting previous runs.
