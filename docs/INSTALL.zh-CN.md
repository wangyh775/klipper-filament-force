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

如果源码位于 `~/kalico` 或其他路径，传入实际目录。安装器会链接插件、清除旧 shim 和字节码，并将 `filament_force.cfg` 自动复制到 `~/printer_data/config`，也可用 `--config-dir` 指定目录。非交互执行也会复制，目标文件已存在时保留原文件。

默认复制基础版 `filament_force.cfg`，保留绝对力和传感器保护，关闭学习、统计堵头、断料判断和模型持久化。进阶版 `filament_force_advanced.cfg` 开启学习、统计堵头、断料判断、模型保存和手动诊断。完整版 `filament_force_full.cfg` 另启用在线 Z 补偿、自动诊断和自动恢复。三选一，切换前保留标定值。按[配置手册](CONFIGURATION.zh-CN.md)填写实测参数并验证后再加载。只开基础监控时，省略 Z 补偿和诊断两个可选段。配置就绪后，在生效的 `printer.cfg` 加入下列 include，再在空闲时重启。

```ini
[include filament_force.cfg]
```

## 检查插件是否已加载

在空闲状态重启 Klipper 后，控制台运行 `FILAMENT_FORCE_QUERY`。确认查询可用且传感器就绪，再按[用户手册](USER_GUIDE.zh-CN.md)完成首次去皮与试打。

**首次打印前必做** — 传感器就绪后，还需按[快速开始第 3、4 步](../README.zh-CN.md#快速开始)测量热态空载参考力，将有符号读数写入 `tare_reference_g`，保存并重启，再将每次去皮命令加入 `PRINT_START`。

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
