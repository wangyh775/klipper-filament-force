# 安装与升级

简体中文 | [English](INSTALL.md) · [首页](../README.zh-CN.md)

## 安装

使用 Klippy 服务账号、兼容的 Klipper/Kalico 源码，以及已标定的 `[load_cell_probe]` 或 `[load_cell]`。打印结束后再安装。

```sh
cd ~
git clone https://github.com/wangyh775/klipper-filament-force.git
cd klipper-filament-force
./install.sh ~/klipper
# 自定义打印机配置目录
./install.sh ~/klipper --config-dir ~/printer_2_data/config
```

如果源码位于 `~/kalico` 或其他路径，传入实际目录。安装器会链接插件、清除旧 shim 和字节码，并将 `filament_force.cfg` 自动复制到 `~/printer_data/config`，也可用 `--config-dir` 指定目录。非交互执行也会复制，目标文件已存在时保留原文件。

复制的是全功能示例，已启用在线 Z 补偿、自动浮空诊断和自动恢复。按[配置手册](CONFIGURATION.zh-CN.md)填写实测参数并验证后再加载。只开基础监控时，省略 Z 补偿和诊断两个可选段。配置就绪后，在生效的 `printer.cfg` 加入下列 include，再在空闲时重启。

```ini
[include filament_force.cfg]
```

## 升级与回滚

先备份正在使用的 CFG、挤出力模型和 Z 账本。按[迁移说明](CONFIGURATION.zh-CN.md#旧配置迁移)迁移，再执行 `git pull --ff-only` 和安装脚本。重启前确认生效 CFG 已改为新格式，原先关闭的功能保持缺段。Git 拉取会保留已有 CFG，这次布局变更应手动升级，便于先迁移再重启。

重启后执行 `FILAMENT_FORCE_QUERY`。回滚时在空闲状态切回已验证提交、重跑安装器，并恢复对应 CFG 和模型备份后重启。Z 账本用于核对偏移，需妥善保留。

可选的 Moonraker 事件转发见[事件接口](EVENTS.zh-CN.md)。
