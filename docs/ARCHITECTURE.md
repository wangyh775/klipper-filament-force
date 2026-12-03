# System architecture

[简体中文](ARCHITECTURE.zh-CN.md) | English · [Home](../README.md)

The Klippy extra turns load-cell force, commanded E motion, tool identity and slicer layer data into fault evidence. Klipper executes motion, temperature control and pause commands. Moonraker provides an optional status and event channel.

![Boundaries between inputs, Klippy roles and external observers](media/en/01-system.svg)

| Component | Responsibility |
|---|---|
| Load cell and firmware | Supply calibrated samples and acquisition times. Firmware executes queued motion and temperature control. |
| Base monitoring | Qualify hot tare and samples, maintain tool and speed-bin histories, and detect jam, runout and protection faults. |
| Fault control | Apply qualified online correction, establish fault pause ownership, and manage free-air diagnosis and bounded recovery. |
| Local persistence | Store healthy model evidence and owned Z offsets. Fault and recovery state is scoped to the print job. |
| Event interface | Publish state changes and force traces. Delivery is independent of local decisions and motion. |

## Print lifecycle

![First detection, optional online correction, pause, diagnosis and recovery](media/en/system-lifecycle.svg)

1. **Qualify the job reference.** Mature restored models are pending validation. Capture the unloaded hot tare and use qualified print windows to validate or learn references.
2. **Detect in parallel while printing.** Absolute force uses raw samples and dwell. Statistical HIGH and LOW use valid E-distance windows. A host watchdog independently monitors sensing and job state.
3. **Try qualified online correction first.** A qualified jam in the configured early layers can request a bounded Z adjustment. Confirm motion and recheck with fresh evidence. A persistent jam without a usable correction enters a fault pause.
4. **Diagnose after authorization.** Once paused and clear, one bounded extrusion provides diagnostic evidence. Compatible force and all recovery gates may permit automatic resume followed by verification.
5. **Handle runout and protection separately.** Runout and sensing or coordinate faults use their own protection paths. Host requests remain subject to motion scheduling.

## Stage references

- [Base detection and first jam](JAM_DETECTION.md) covers samples, windows, models, runout and watchdog protection.
- [Early-layer online Z correction](Z_ADJUSTMENT.md) covers eligibility, steps, verification and the ledger.
- [Free-air diagnosis](DIAGNOSTIC.md) covers pause ownership, results and recovery eligibility.
- The [reference manual](CONFIGURATION.md) and [event protocol](EVENTS.md) define user actions and external observation.

Force compatibility describes the relationship between observed load and the reference. Qualify actual material flow, motion direction and independent interlocks on the machine.
