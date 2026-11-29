# Framework refactoring / 框架升级 (phases A1–A2)

Baseline: PR #6 at `1437f0899b807af7c87bdb235d2a369d5d3e3acc`. Stacked draft only; no deployment or new features.

- Signal primitives moved verbatim to signal_core; force_signal remains a compatibility facade. Internal consumers use the independent module.
- Existing calibration/spike routines moved to calibration; legacy names remain exported.
- ToolForceHistory composes RollingForceHistory rather than inheriting it. Learning policy owns admission and sample append; the legacy coordinator still preserves exact ordering (cross-reference gate, bin update, HIGH score, global LOW update). No threshold or maturity change.
- OperatingContext carries existing E speed, tool, short-bead flag and host event time into the legacy detection call. Future layer, acceleration, corner and temperature observations remain None; no new sampling or gating.
- CFG, G-code, model JSON, event schema and first-layer fixed-step/recovery behavior unchanged. No Monitor dependency.

A2: pure band_detection scores read-only references, confirmation owns the consecutive-window state, detection_pipeline coordinates the existing sample update and scoring order, and detection_policy remains a compatibility facade. No new algorithm, context gate, threshold, model format or runtime command. Legacy confirmation fields forward to one state per history or jam stream. Restored-reference validation is still coordinated in the pipeline.

Remaining: model snapshots/lifecycle, protection controller, incident ownership, diagnostic and recovery execution transactions. Do not mix feature development with this refactor. Run existing pytest and ty checks; hardware validation is separate.

本阶段仅进行框架提取：独立信号处理、校准模块、模型组合替代继承、学习准入与样本写入接口、工况数据接口。严格保留原有计算顺序及参数，首层、加减速和转角等尚未采集的信息保留为空，不新增学习规则或控制功能。后续拆分检测协调、持久化、安全保护及诊断恢复执行；不直接合并部署。CI 与实机验证尚待完成。

A2：拆分只读评分模块、连续窗口确认状态与旧算法协调器，保留旧导入接口、速度分组更新后 HIGH 评分的顺序、恢复模型校验和短线段过滤语义。无新增检测、学习或补偿功能。
