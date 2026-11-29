# Framework refactoring / 框架升级 (phases A1–G)

Baseline: PR #6 at `1437f0899b807af7c87bdb235d2a369d5d3e3acc`. Stacked draft only; no deployment or new features.

- Signal primitives moved verbatim to signal_core; force_signal remains a compatibility facade. Internal consumers use the independent module.
- Existing calibration/spike routines moved to calibration; legacy names remain exported.
- ToolForceHistory composes RollingForceHistory rather than inheriting it. Learning policy owns admission and sample append; the legacy coordinator still preserves exact ordering (cross-reference gate, bin update, HIGH score, global LOW update). No threshold or maturity change.
- OperatingContext carries existing E speed, tool, short-bead flag and host event time into the legacy detection call. Future layer, acceleration, corner and temperature observations remain None; no new sampling or gating.
- CFG, G-code, model JSON, event schema and first-layer fixed-step/recovery behavior unchanged. No Monitor dependency.

A2: pure band_detection scores read-only references, confirmation owns the consecutive-window state, detection_pipeline coordinates the existing sample update and scoring order, and detection_policy remains a compatibility facade. No new algorithm, context gate, threshold, model format or runtime command. Legacy confirmation fields forward to one state per history or jam stream. Restored-reference validation is still coordinated in the pipeline.

B–F extraction: protection_controller owns watchdog, pause escalation, hard-force evaluation and window-quality path; fault_controller owns job reset, trip, pause acknowledgement and hooks; diagnostic_controller owns the free-air sequence; recovery_controller owns manual/automatic recovery, Z cleanup and verification; model_lifecycle owns checkpoint orchestration; model_codec validates detached schema-1 snapshots; event_adapter owns best-effort event publication. IncidentContext separates local generation from the legacy event anchor. Public event_id/incident_id relation remains unchanged. Controllers are explicit typed host functions, not fully independent instances; the host still owns configuration and several shared runtime fields, with compatibility forwarding methods to preserve callback and test behavior. Narrow capability interfaces, complete ownership audit and behavior-differential/fault injection remain for G/H. Do not mix feature development with this refactor. Run existing pytest and ty checks; hardware validation is separate.

本阶段仅进行框架提取：独立信号处理、校准模块、模型组合替代继承、学习准入与样本写入接口、工况数据接口。严格保留原有计算顺序及参数，首层、加减速和转角等尚未采集的信息保留为空，不新增学习规则或控制功能。后续拆分检测协调、持久化、安全保护及诊断恢复执行；不直接合并部署。CI 与实机验证尚待完成。

A2：拆分只读评分模块、连续窗口确认状态与旧算法协调器，保留旧导入接口、速度分组更新后 HIGH 评分的顺序、恢复模型校验和短线段过滤语义。无新增检测、学习或补偿功能。

B–F：提取保护、故障生命周期、浮空诊断、恢复及 Z 事务、模型生命周期与事件发布执行模块；模型快照校验不再依赖检测对象。独立故障上下文与旧事件关联锚点分开，公开事件协议不变。为保持原有时序，控制器仍经类型化宿主访问共享状态，入口保留兼容委托；后续 G/H 进行能力接口、状态所有权审查、行为差分和故障注入。无功能新增。

Additional independent boundaries: protection.hard_force_transition (pure dwell), diagnostic_policy.select_pulse (unchanged pulse planning), z_transaction (coordinate staging, commit and reconciliation through explicit callbacks), json_store (atomic storage independent of model and Z schemas). The model store remains the legacy runtime-book adapter; Z ownership uses the generic storage directly. No change to settings or event schema.

G review: replace redundant forwarding bodies with explicit class method bindings; retain method names, arguments, callback registration, test overrides and original execution order. Pure recovery imports only band scoring; runtime code uses concrete owning modules rather than compatibility facades where practical. Event adapter uses a small structural host port, model shutdown ownership moves to fault control. The controller bodies still use the shared Klippy host (protection ~57, fault ~63, diagnostic ~50, recovery ~81, persistence ~48 distinct field/method names before G); no claim of complete dependency inversion. A separate safety fix gives queued protection generation ownership and resets the queue at job boundary; stale callbacks cannot erase newer tickets. This was present in #6, not a new feature.

G import isolation: the package resolves its original public Klippy entrypoints lazily, retaining their identities and discoverability. A fresh-process test verifies that importing pure model, recovery, scoring and protection primitives does not load the runtime adapter or detection pipeline. Explicit method bindings preserve bound signatures and instance overrides; their defining module changes intentionally.
