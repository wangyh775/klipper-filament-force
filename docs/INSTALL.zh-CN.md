# 安装

简体中文 | [English](INSTALL.md) · [首页](../README.zh-CN.md)

![插件链接、示例复制及 include 路径](media/zh-CN/installation-paths.svg)

## 安装插件

使用 Klippy 服务账号、兼容的 Klipper/Kalico 源码，以及已标定的 `[load_cell_probe]` 或 `[load_cell]`。打印结束后再安装。

确认生效的配置中有 `[virtual_sdcard]`，用于文件打印与提供打印状态，以及 `[pause_resume]`，用于默认故障暂停与恢复。添加前先检查本机已有的 include。

```sh
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
# 自定义打印机配置目录
./install.sh ~/klipper --config-dir ~/printer_2_data/config
```

如果源码在 `~/kalico`，请传入实际路径。安装器会将四个 CFG 覆盖复制到 `~/printer_data/config`，可用 `--config-dir` 更改路径。内容不同的旧文件先备份到该目录下的 `.filament-force-backup-*/`，扩展名为 `.bak`。重启前请从备份合并传感器、去皮参考值、模型开关和其他实机参数。

主文件必选，默认关闭学习、统计判堵、断料和模型持久化。按需取消下面的注释以启用在线 Z 补偿、浮空诊断或两者。诊断默认手动执行，自动恢复关闭。安装器不改 `printer.cfg`。请移除旧整套配置的引用，避免通配符意外启用可选段。

```ini
[include filament_force.cfg]
# [include filament_force_z_adjust.cfg]
# [include filament_force_diagnostic.cfg]
# [include filament_force_recording.cfg]
```

实验记录另需在第四个文件中设置 `enabled: True`。参见[原始数据与完整性检查](RECORDING.md)。

## 检查插件是否已加载

在空闲状态重启 Klipper 后，控制台运行 `FILAMENT_FORCE_QUERY`。确认查询可用且传感器就绪，再按[用户手册](USER_GUIDE.zh-CN.md)完成首次去皮与试打。

**首次打印前必做** — 传感器就绪后，还需按[快速开始第 3、4 步](../README.zh-CN.md#快速开始)确认实机绝对力阈值 `oh_shit_force`，测量热态空载参考力，将有符号读数写入 `tare_reference_g`，保存并重启，再将每次去皮命令加入 `PRINT_START`。

## 可选 Moonraker 通知组件

```bash
cd ~/klipper-filament-force
./install.sh ~/klipper --moonraker-dir ~/moonraker
```

路径按实际 Klipper/Kalico、Moonraker 源码目录替换。安装器将独立组件软链接到 moonraker/components，不修改核心源码、不自动编辑配置。空闲时在 moonraker.conf 加入下列配置并重启 Moonraker。

```ini
[filament_force_events]
```

```bash
sudo systemctl restart moonraker
```

订阅和投递约定见[事件协议](EVENTS.zh-CN.md)。
