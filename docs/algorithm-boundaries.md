# Algorithm module boundaries / 算法模块边界

This is an extraction-only refactor. Existing configuration, model JSON schema/fingerprint, force window math, detection thresholds, first-layer fixed step, pause/resume and Moonraker event schema are unchanged. No new model or control strategy is enabled.

- force_signal.py: calibrated samples, filtering and forward-E windows; legacy names are compatibility exports.
- force_model.py: speed-bin selection, rolling sample storage, mean/stdev and existing count-only maturity.
- learning_policy.py: existing admission predicates (initial learning, healthy band, 90% lower drift gate, cross-reference and restored validation gate).
- detection_policy.py: thresholds, anomaly classification, per-tool confirmation, restored validation. ToolForceHistory is a compatibility subclass of the pure rolling history; ToolForceBook coordinates per-bin and global histories. The model layer does not depend on detection.
- first_layer.py: existing eligibility, recovery gate and adjustment counters.
- z_strategy.py: pure fixed-step and cumulative budget calculation.
- recovery.py: diagnostic reference, recovery verification and saved coordinate transformation.
- filament_force.py: Klippy adapter and orchestration; the existing execution transaction remains here.

The detection entrypoint observe_restored now accepts allow_learn=False, without disabling scoring or confirmation. The default True preserves existing behavior. The existing legacy short-bead filter still skips both detection and learning. New learning gates must be discussed separately; restored reference validation and model maturity have not been changed. Persistence uses the existing ToolForceBook adapter and format.

本轮仅提取模块边界，不改变算法、默认参数、模型文件格式及指纹、事件协议或恢复策略。force_model 独立负责速度分组及滚动统计；learning_policy 负责已有学习准入；detection_policy 负责异常评分、连续确认及恢复模型验证；first_layer 负责首层资格与计数；z_strategy 仅负责固定步长及累计预算；主模块负责 Klippy 对接和执行协调。ToolForceHistory / ToolForceBook 保留兼容适配，force_signal 保留旧导入名称。observe_restored 可通过 allow_learn=False 禁止模型更新但保留异常判断，默认不改变。尚未新增首层/转角/加减速学习门控、收敛判据、自适应补偿、双模型或放大补偿上限。原有恢复执行事务仍在主模块；不新增框架或 Monitor 依赖。
