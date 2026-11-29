# Architecture and module boundaries

[简体中文](algorithm-boundaries.zh-CN.md) | English

```mermaid
flowchart TD
 A["Calibrated load cell"] --> S["signal_core: force and E windows"]
 E["E position and time"] --> S
 A --> H["protection_controller"]
 S --> Q{"Qualified window?"}
 Q -->|yes| P["detection_pipeline"]
 Q -->|repeated invalid| H
 P --> M["force_model / learning_policy"]
 P --> B["band_detection / confirmation"]
 B --> F["fault_controller / IncidentContext"]
 H --> F
 F --> D["diagnostic_controller / free_air"]
 D --> R["recovery_controller / Z transaction"]
 R --> F
 M --> J["model_codec / json_store"]
 F --> T["event_adapter / EventJournal"]
 T --> N["Moonraker"]
 F --> G["Klippy actions / shutdown"]
 R --> G
```

| Module | Responsibility |
|---|---|
| `signal_core / calibration / context` | Signal primitives, calibration, context |
| `force_model / learning_policy` | Rolling statistics and admission |
| `band_detection / confirmation` | Read-only score and confirmation state |
| `detection_pipeline` | Existing ordered orchestration; composition not inheritance |
| `force_signal / detection_policy` | Compatibility exports |
| `protection / protection_controller` | Hard dwell, baseline, watchdog |
| `incident / pause_context / fault_controller` | Incident and pause ownership, actions |
| `free_air / diagnostic_policy / diagnostic_controller` | Pulse analysis, planning, execution |
| `first_layer / z_strategy / z_transaction / z_ownership` | Eligibility, fixed step, transaction, ledger |
| `recovery / recovery_controller` | Verification and execution |
| `model_codec / model_store / model_lifecycle / json_store` | Schema, adapter, checkpoints, atomic IO |
| `events / event_adapter / filament_force_events.py` | Journal, event port, Moonraker bridge |
| `filament_force.py` | Host state and scheduling |

ToolForceHistory composes RollingForceHistory and ConfirmationState. Pure modules import independently. Controllers still share concrete host state; this is partial dependency inversion. PR #6 extended the sampling fingerprint, so earlier main models may be incompatible; PR #7 preserves #6 schema/fingerprint. No Monitor dependency or new algorithms.

[Principles](principles.md) · [G review](ARCHITECTURE_REVIEW_G.md) · [H validation](H_VALIDATION.md)
