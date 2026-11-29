# System architecture

English | [简体中文](ARCHITECTURE.zh-CN.md) · [Home](../README.md)

> Based on the implemented integrated v0.2 runtime. Figures describe functional design and logical flow, not measured performance or planned features. Automatic diagnosis, recovery and first-layer correction are opt-in and require separate hardware acceptance.

## 1. System overview

filament_force is a Klippy host-side extrusion-anomaly monitoring and bounded fault-recovery framework. Its goal is a closed loop from force sensing, normal-reference learning and anomaly detection to acknowledged fault pause, secondary diagnosis and recovery verification, not merely a threshold alarm.

![Fig. 01 System architecture](media/en/01-system.svg)

Inputs are calibrated load-cell samples, extruder motion and print-job context. The framework produces suspected jam, runout or protection faults, owns and acknowledges its fault pauses/resumes, and executes configured local actions. Moonraker is an optional event bridge; external monitors do not participate in local protection or automatic recovery decisions. Model and Z-transaction persistence are local.

| Boundary | Responsibility |
|---|---|
| Load cell and firmware | Calibrated force and timestamps; firmware owns motion, heating and physical execution |
| filament_force | Quality, baseline, features, model, detection, diagnosis, fault lifecycle and bounded recovery |
| Klippy / G-code | Pause, resume and user-defined actions; host shutdown requests where required |
| Moonraker and consumers | Optional event forwarding, observation and external policies; not a replacement for local protection |

## 2. Functional architecture

![Fig. 02 Functional architecture](media/en/architecture-flow.svg)

The five layers express responsibilities, not a single sequential execution chain. The absolute-force path runs on eligible raw samples, statistical detection on completed forward-E windows, and the independent watchdog on a host timer.

| Layer | Responsibility | Output |
|---|---|---|
| Acquisition | Force and sample time, commanded past E position, tool and print context | Force and operating context |
| Signal processing | Sample validity, stationary baseline, retract exclusion, filter, E-distance accumulation and window quality | Raw baseline deviation, eligible features and speed |
| Model and detection | Speed-bin and global references, learning and restore validation; absolute force, HIGH and LOW | Independent evidence and reference trust |
| Fault decisions | Fault latch, pause acknowledgement, diagnosis, recovery eligibility and verification | Pause, wait, recover or fail |
| Execution and interfaces | Local actions, model and coordinate transaction storage, queries/logs/events | Machine actions and observation |

Independent protection spans layers: stale samples, missing baseline, repeated invalid windows, unacknowledged fault pause or unresolved Z ownership can request protection without model maturity or remote consumers. Host scheduling and queued motion still limit stopping performance.

## 3. End-to-end operating flow

![Fig. 03 End-to-end operating flow](media/en/system-lifecycle.svg)

Repeated lettered destinations identify the same logical entry; implementation call details, not fault branches, are omitted.

**Monitoring (A).** Load stored references at startup, arm with the print job, and lock a stable idle baseline. The hard path observes raw baseline deviation; the statistical path extracts features from eligible E-distance windows, validates restored references, gates learning and scores HIGH/LOW. Without confirmed evidence, monitoring continues; only eligible admitted windows train. Unlearned, short, invalid and verification windows must not all be treated as healthy.

**Initial jam handling (B).** Absolute-force and statistical HIGH trips share the JAM entry. Persistent restored-reference mismatch can also enter conservatively, without automatic recovery eligibility. Record incident context and optional force telemetry, request a module-owned fault pause and acknowledge actual paused state. Only then execute preparation, drain the queue and remain paused. The default preparation hook neither moves nor grants clearance. If diagnosis is disabled, not authorized or not ready, remain paused.

**Secondary diagnosis.** With verified free-air clearance, the same tool, extrusion-ready original temperature context and a positive qualified force cap, execute bounded extrusion pulses. Repeated high resistance invokes the confirmed-jam action and remains paused; compatible force proceeds to recovery eligibility. LOW, mixed, invalid-reference and insufficient-sample results do not authorize automatic resume. A force-limit hit stops subsequent pulses and requests host shutdown by default.

**Runout and protection (C).** Statistical LOW uses the separate runout action and fault pause, not automatic JAM diagnosis/recovery. Independent protection handles sensor and unsafe recovery states and can escalate to shutdown. A manual module pause does not fabricate JAM. After resolving the cause, supervised recovery uses the owned-fault interface; native pause uses native resume.

**Bounded recovery (D).** Automatic recovery requires an explicit request, enabled option, reference-compatible diagnosis, eligible source, owned pause, same tool/temperature, known layer, qualified resume hook and budget. Layer 1 requires additional correction gates; disabled first-layer correction is not a fallback to ordinary recovery. Later layers do not change Z. After preparation qualify a fresh idle baseline, stage any first-layer coordinate transaction, execute and acknowledge resume, and check the actual Z origin before committing.

**Verification and exits.** Automatic recovery uses a dedicated verification state with learning frozen and trusted references. Consecutive healthy windows return to monitoring. Only eligible HIGH with remaining budget and required improvement can trigger a fresh jam pause and diagnosis. LOW, timeout, lack of trusted evidence until timeout, failed actions or refused retries hold or restore the fault pause. Manual resume acknowledgement returns directly to supervised monitoring, not the automatic verification state. Shutdown, cancel or job completion ends the job; no automatic cross-restart resume.

## 4. Fault diagnosis and decisions

| Trigger / result | Local decision | Automatic recovery |
|---|---|---|
| Absolute-force dwell / statistical HIGH | Suspected jam; fault pause, optional authorized diagnosis | Only after compatible diagnosis and all gates |
| Persistent restored-reference mismatch | Conservative pause, preserve pending reference | No |
| Statistical LOW | Runout action and fault pause | No; supervised repair |
| Sensor / coordinate protection fault | Independent protection pause, possible shutdown request | No |
| Persistent high free-air resistance | Confirmed-jam action; remain paused | No |
| Compatible free-air force | Wait for recovery eligibility | Conditional, not proof of flow |
| Low / inconclusive diagnosis | Remain paused, manual investigation | No |
| Diagnostic force limit | Stop further pulses; default shutdown request | No |
| Failed automatic verification | Retry only for eligible HIGH, otherwise pause | Bounded |
| Repaired fault and manual recovery request | Owned pause, safety gates and acknowledgement | Manual path |

Force anomalies infer resistance/feed loss rather than directly measure nozzle geometry or actual material flow. Compatible free-air force does not prove print-contact resistance is the only cause.

## 5. Operating state machine

![Fig. 04 Operating state machine](media/en/09-fsm.svg)

| State | Meaning and transitions |
|---|---|
| Monitoring | Arm/disarm with job; eligible detection and learning |
| Preparing | Request fault pause; acknowledge before preparation |
| Waiting for diagnosis | Remain paused awaiting optional clearance |
| Diagnosing | Bounded pulses and classification; no print-model training |
| Confirmed high resistance | Confirmed-jam action; wait for repair |
| Waiting for recovery | Compatible diagnosis; await eligible recovery |
| Resuming | Automatic or manual action and actual acknowledgement |
| Verifying | Automatic only; freeze learning, confirm health and bound retry |
| Failed | Failure reason; no unauthorized continuation; supervised repair if owned pause |

Pause ownership and pending lockout are independent constraints; a recovery-state name is not permission to resume. Callbacks must belong to the current generation. Ordinary pause ownership is not claimed. Native RESUME is not intercepted; the independent watchdog detects bypass rather than guaranteeing instantaneous interception.

## 6. Interfaces and action hooks

| Interface | Responsibility |
|---|---|
| Fault pause / resume | Dedicated lifecycle commands; defaults to native actions, optional weak overrides |
| Jam preparation / confirmed resistance | Custom preparation and confirmed-jam hooks; explicit clearance; default remains paused |
| Runout action | Optional separate template, not automatic JAM recovery |
| Query / debug | Model, baseline, quality, source, recovery and Z transaction state |
| Events | Local fault and bounded trace events; optional Moonraker bridge |

See [user guide](USER_GUIDE.md), [recovery](RECOVERY.md) and [events](EVENTS.md) for command, macro and payload contracts. Event delivery is best effort and does not acknowledge motion.

## 7. Reliability and boundaries

- Separate stream-health protection and anomaly scoring; hard detection does not need a statistical reference.
- Per-tool speed-bin/global histories and restart validation; do not overwrite pending references with anomalous evidence.
- Owned and acknowledged fault actions with generation guards; ordinary pauses remain independent.
- Bounded automatic recovery, timeout, fixed-step first-layer correction and coordinate transaction; unresolved restart ledger requires human reconciliation.
- Local protection is independent of Moonraker, Monitor and other consumers. Host pause/shutdown requests are not hardware interlocks.
- No continuous mechanical rebound detector, multivariate acceleration/temperature force model, direct flow observation or cross-restart fault resume is implemented. Schematic figures and synthetic tests do not establish hardware performance.

## 8. Technical references

See [complete algorithm](ALGORITHM.md) for the mathematical and execution sequence. Specialized details: [force model](FORCE_MODEL.md), [jam detection](JAM_DETECTION.md), [runout detection](RUNOUT_DETECTION.md), [diagnosis](DIAGNOSTIC.md), [recovery](RECOVERY.md), [protection](PROTECTION.md), [configuration](CONFIGURATION.md), [testing](TESTING.md).

<details>
<summary>Developer reference: source responsibilities</summary>

| Function | Source |
|---|---|
| Signal, calibration, context | [signal_core](../src/filament_force/signal_core.py), [calibration](../src/filament_force/calibration.py), [context](../src/filament_force/context.py) |
| Model, scoring, confirmation, coordination | [force_model](../src/filament_force/force_model.py), [learning_policy](../src/filament_force/learning_policy.py), [band_detection](../src/filament_force/band_detection.py), [confirmation](../src/filament_force/confirmation.py), [detection_pipeline](../src/filament_force/detection_pipeline.py) |
| Protection and fault | [protection](../src/filament_force/protection.py), [protection_controller](../src/filament_force/protection_controller.py), [fault_controller](../src/filament_force/fault_controller.py), [pause_context](../src/filament_force/pause_context.py) |
| Diagnosis, recovery and transaction | [free_air](../src/filament_force/free_air.py), [diagnostic_controller](../src/filament_force/diagnostic_controller.py), [recovery_controller](../src/filament_force/recovery_controller.py), [z_transaction](../src/filament_force/z_transaction.py) |
| Host and persistence | [filament_force](../src/filament_force/filament_force.py), [model_lifecycle](../src/filament_force/model_lifecycle.py), [json_store](../src/filament_force/json_store.py) |
| Events | [events](../src/filament_force/events.py), [event_adapter](../src/filament_force/event_adapter.py), [Moonraker component](../src/filament_force_events.py) |

Pure algorithms import separately; controllers still share concrete host state, not separate installed plugins or complete dependency inversion. Local incident context, pause ownership and public event identity have distinct roles. Compatibility exports preserve existing interfaces.

</details>
