# Changelog / 更新记录

## Unreleased (documentation baseline 25b359b)

- Merged confirmation lifecycle, bounded free-air diagnosis, dual action hooks, opt-in recovery and first-layer correction, event journal and sensor trace (PRs #3 and #4).
- Documentation reorganization: bilingual guides and editable SVG figures. No firmware changes in this documentation PR.
- Hardware validation, instantaneous queued motion cancellation, and lossless ADC archive remain outstanding.

- 已合并确认生命周期、浮空诊断、双策略、可选恢复与首层补偿、事件队列及轨迹。
- 双语文档与 SVG 重构，不修改功能代码。
- 实机验收、队列即时中止与全量 ADC 存档尚未完成。

## v0.2 integration (PR #6 + #7) / 框架整合

- Reliability and modular framework; 218 automated tests including 14 differential cases at 0ef48ecf; hardware acceptance pending.
- Merge #5 bilingual handbook and #7 illustrated principles. Canonical configuration reference: CONFIGURATION.md / CONFIGURATION.zh-CN.md (74 entries). Preserve SVG gallery and event fixture. No runtime code changes in this merge resolution.
- 保留 #5 双语工程手册及 #7 图解原理；统一配置手册，保留 SVG 图集与事件样例。实机验收待完成。

## Documentation consolidation (PR #8) / 正式文档整合

- 13 bilingual subject handbooks; retire phase-specific review notes after migrating current technical content into authoritative pages. Git/PR history preserves review provenance.
- Document two primary jam algorithms, separate time filtering, distance evaluation and rolling model history. Correct presence-test feedrate units (mm/s). Convert flowcharts and project mark to native SVG. No runtime or active CFG changes.
- 整合13类中英文正式手册；迁移有效技术内容，移除阶段性审查文件；Git/PR保留开发历史。区分两种首次堵头算法及三类窗口，修正主动检查速度单位；流程图及标识原生SVG。运行代码及实际CFG值不变。
