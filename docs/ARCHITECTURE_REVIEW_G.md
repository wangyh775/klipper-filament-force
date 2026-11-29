# G — Architecture review / 架构专项审查

Baseline of review: PR #7 `92395305b44ea44927ce22e24f154a5a5f44271e`; original behavior comparison reference PR #6 `1437f0899b807af7c87bdb235d2a369d5d3e3acc`. Scope: no new detection, learning or Z algorithms. Review is static and regression-suite based, not hardware qualification.

## Findings and dispositions

| Priority | Finding | Disposition |
|---|---|---|
| P1 safety | The job-reset path cleared the watchdog queue timestamp but not the queued latch, and a stale callback unconditionally cleared the latch in finally. A blocked old callback could delay protection or clear the next job's queued request. Present in PR #6. | Separate fix `6b20adb`: centralize enqueue/release, reset queue at job boundary, guard release by generation; regression covers old callback/new ticket. |
| P1 architecture | Extracted controllers still receive the entire concrete host. Before G, distinct referenced host attributes (including method names) were protection 57, fault 63, diagnosis 50, recovery 81, persistence 48. These are dependency breadth indicators, not complexity scores. | Partial: narrow event port and independent import paths; execution controllers still require capability/state decomposition. Do not label them standalone plugins. |
| P1 validation | Passing regressions do not establish equivalence for every trace, especially restored references, generation changes, and pause/Z recovery. | H: compare baseline and candidate deterministically, inject callback and persistence failures, then hardware validation. |
| P2 architecture | `local_generation` is local incident metadata; actual callback invalidation uses generation, pause ownership uses PauseContext and pending actions, legacy public incident_id is still event-derived. | Preserve wire format and behavior; audit single ownership before promoting the internal ID to an authoritative control identifier. |
| P2 dependency | Pure recovery used the compatibility detection facade; importing any package submodule eagerly loaded runtime adapter. | Direct band scoring import, lazy package entrypoint with clean-process test. |
| P2 maintenance | 54 trivial host delegation methods duplicated signatures; some extracted imports were unused. Persistence shutdown also directly mutated diagnostic/recovery state. | Explicit method bindings, remove redundant imports, move shutdown coordination to fault controller. |
| P2 efficiency | Post-update HIGH reference lookup constructed a list of per-bin model objects on each window even though history already conforms to ForceStatistics. | Use existing histories directly; same lookup and order. |

## Ownership map and remaining work

- Statistical samples: RollingForceHistory; confirmation: ConfirmationState; orchestration: Detection Pipeline.
- Signal/baseline: current host plus SampleHealth/StableBaseline; protection request generation is explicitly tracked, but host still owns several fields.
- Fault: IncidentContext, PauseContext and MonitorActions pending lockout have distinct roles; recovery state and job budgets remain shared with host.
- Diagnostic: FreeAirDiagnostic samples/results and controller sequence; motion, temperature and permission checks still host-mediated.
- Z: ZOwnership ledger and Z transaction; first-layer fixed-step strategy remains unchanged.
- Persistence: codec and atomic JSON store independent; checkpoint scheduling and dirty/result metadata still host-mediated.
- Events: EventJournal and narrow EventHost adapter; public schema 1 unchanged. No Monitor/Hermes dependencies.

## Merge gate

G is a partial architectural cleanup, not proof of total decoupling. H must cover deterministic replay of sample histories, matching and mismatching restored references, skipped windows, pause/recovery generation invalidation, sensor timeout, macro faults, Z staged failure and model checkpoint failures. Hardware qualification is still required before deployment. Do not change public CFG/G-code, model JSON or Moonraker event semantics as part of H. Do not broaden scope to acceleration/layer learning or new control algorithms.
