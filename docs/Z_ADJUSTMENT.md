# Early-layer online Z correction

[简体中文](Z_ADJUSTMENT.zh-CN.md) | English · [Home](../README.md)

Add `[filament_force_z_adjust]` to enable online correction. This stage can increase nozzle clearance during printing before a fault pause. `z_adjust_first_layers` counts eligible layers from layer 1.

## Eligibility and the three Z quantities

Only confirmed hard-force or statistical HIGH jams qualify. Both the observed and queued layer must qualify, as must job state, valid tare, current tool, homing, cooldown and remaining budgets. Check both the G-code Z condition and physical destination against axis limits.

![G-code Z ceiling, single lift and cumulative offset](media/en/z-clearance.svg)

- `first_layer_z_max_height` limits the G-code Z at trigger time. The other conditions still apply if omitted.
- `first_layer_z_step` is the fixed positive offset for a single correction.
- `first_layer_z_max_total` limits the total plugin-owned correction per job, separately from current G-code Z.

## Selecting the correction

Hard-force trips use the fixed step. Statistical HIGH can use the fixed step or force error. The latter divides observed force minus the trusted speed-bin expectation by the measured force-to-gap slope. The result is limited by the hard 0.05 mm per-step cap and remaining cumulative budget. A missing trusted reference, nonpositive result or exhausted budget prevents this correction. See the [configuration reference](CONFIGURATION.md#filament_force_z_adjust) for values and examples.

## Motion confirmation, verification and cleanup

![Offset intent, motion confirmation, commit and manual reconciliation](media/en/z-offset-ledger.svg)

1. Persist the original and expected origins and the intended offset.
2. Queue the native `SET_GCODE_OFFSET` action and check the origin and planned completion time.
3. Commit after motion confirmation, clear pre-move evidence and verify with the primary detector and `recover_windows`. Persistent jam without available correction enters the [fault pause and free-air path](DIAGNOSTIC.md).
4. At job exit, subtract the owned part when the origin agrees. After an ambiguous failure or restart, reconcile physical coordinates at idle before acknowledging the ledger with `FILAMENT_FORCE_Z_ACK CONFIRM=1`.

Follow the [user guide](USER_GUIDE.md) to verify that a positive correction increases nozzle clearance before enabling this stage.
