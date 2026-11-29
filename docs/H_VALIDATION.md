# H — Behavioral equivalence and fault injection / 行为等价与故障注入

Baseline: PR #6 `1437f0899b807af7c87bdb235d2a369d5d3e3acc`.
Candidate: PR #7. No new detection, learning or compensation features.

## Reproduce

From a Git checkout with the pinned revision available:

```sh
uv sync
uv run pytest
uv run ty check src tests
uv run pytest tests/test_behavior_equivalence.py -v
```

CI fetches full history and fails if the baseline is absent. Local source archives without the commit skip only the differential test, with an explicit reason. Each probe executes both actual source revisions in separate Python processes. Wall-clock timestamps and UUID randomness are normalized; force values, model histories, score and confirmation fields, command order, lockout, event schema and event links are compared directly. Test input is synthetic, not PEEK hardware measurement.

## Coverage

| Area | Probe / injection |
|---|---|
| H1/H2/H3 | Three seeds, 1000 mixed inputs per seed plus 105 initial observations per seed; 3 tools, 5 speed bins, restarts, invalid values, skip/freeze, time gaps, reset; compare samples/statistics/decision/pending validation after each step. |
| H1/H4 | 400 synthetic extrusion segments, retract/unretract, idle and window quality; stale/duplicate/future samples and baseline qualification; actual force callback rejects dwell spanning gaps. |
| H2 | Snapshot data/validation, invalid schema/fingerprint/tool/bins/nonfinite values; real file roundtrip; injected write/fsync/replace failures leave previous file unchanged. |
| H3/H5 | Mocked host jam (band/hard/model validation), runout, pause exception, preparation exception, watchdog; compare scripts, shutdown, pending state, recovery state and events. Existing regressions cover resume acknowledgment and supervisor timeout. |
| H6 | Diagnostic pulse results and fixed Z step policy; staged/committed/restarted Z ledger; changed PAUSE_STATE, stage/commit persistence errors and ambiguous origin cannot authorize unsafe coordinate modification. |
| H7 | Native event journal failure cannot block local fault pause; compare actual Moonraker notification registration, subscription, ordered full force-window forwarding, duplicate/malformed rejection, reconnect and new boot. |
| H8 | Review generation ownership of protection/diagnostic asynchronous requests, runtime dependency boundaries, persisted schema and external API. |

## Explicit safety exceptions to equivalence

- G commit `6b20adb`: stale protection callback must not clear new job's ticket; reset releases the old ticket.
- H commit `ed949eb`: diagnostic shutdown latch has generation ownership. An old queued request cannot suppress a later generation's limit request or clear its latch. A stale callback cannot stop a new generation. Thresholds and normal stop behavior remain unchanged.
- Both changes are covered by dedicated candidate regression tests, not silently masked in the replay.

## Review limits and deployment gate

Differential tests demonstrate equality for the enumerated inputs, not every possible trace. Host tests use mocks, not real Klippy scheduling, heaters, servo motion or load-cell ADC. Automatic diagnosis/resume and Z coordinate safety still require supervised hardware qualification. The test suite does not claim a full real-world end-to-end automatic recovery trajectory replay. Fault, protection, diagnosis and recovery controllers retain concrete shared-host dependencies; G's ownership review remains a follow-up architecture task. No changes to public CFG, G-code, schema-1 model files or Moonraker notifications. Keep PR draft until hardware validation and acceptance of the remaining architecture tradeoffs; no direct deployment.

中文摘要：基于固定 PR #6 源码的双进程差分验证、合成工况逐窗口比较、文件及坐标事务故障注入、Moonraker 消息协议对照。两处代次保护竞态修复是明确允许的安全差异，不新增检测或补偿算法。自动恢复完整实机链路、传感器真实数据以及控制器共享宿主状态仍需进一步验证与审查。
