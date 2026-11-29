# Extrusion-force model and learning

English | [简体中文](FORCE_MODEL.zh-CN.md) · [Home](../README.md) · [System architecture](ARCHITECTURE.md)

> Current v0.2; diagrams are schematic, hardware qualification outstanding.

![Speed-bin references](media/en/04-bins.svg)

## Sliding force filter

$$R_i=\frac{1}{n_i}\sum_{t_i-T_r\le t_j\le t_i}F_j,\qquad T_r=0.05\,\mathrm{s}$$

The moving average advances at accepted sample timestamps within the active E window. The sample queue is cleared when that E window resets. This is not a continuous filter across window boundaries. At a hypothetical uniform 660 SPS, 50 ms corresponds to about 33 samples; actual counts depend on timestamp spacing and window start. It only smooths force; it does not directly trigger a jam.

## Distance-based force feature

$$S_k=\sum_{j\in k}\Delta E_j^+\ge L_E,\qquad L_E=7\,\mathrm{mm}$$

$$x_k=\frac{1}{N_k}\sum_{i\in k}|R_i-F_0|,\qquad \bar v_k=\frac{\sum_{j\in k}v_j\Delta E_j^+}{\sum_{j\in k}\Delta E_j^+}$$

E means commanded filament travel, not XY path length or measured melt output. The host polls E at 250 ms by default. Once the accumulated eligible E distance reaches 7 mm, emit one feature and reset the entire accumulator; the overshoot is not carried forward. Successive completed evaluation windows are non-overlapping, not a sliding 7 mm window. Retract and matching unretract are excluded; long idle clears partial windows; the first post-idle window shorter than min_learn_s is skipped for both learning and scoring. Continuous extrusion is not skipped merely for a short duration. Sample count, gap and coverage must qualify; an empty window produces no score.

### Effective forward E

Let $\Delta E_j=E_j-E_{j-1}$ be the difference between consecutive polled past commanded E positions and $q_{j-1}$ the outstanding retraction distance. The effective advance and remaining debt are

$
(\Delta E_j^+,q_j)=
\begin{cases}
(0,q_{j-1}-\Delta E_j), & \Delta E_j<0\\
(\max(0,\Delta E_j-q_{j-1}),\max(0,q_{j-1}-\Delta E_j)), & \Delta E_j\ge0
\end{cases}
$

Effective speed is $\Delta E_j^+/\max(u_j-u_{j-1},10^{-6})$, with host monotonic time $u_j$. Default speed below 0.5 mm/s is idle; idle over 0.3 s resets the partial window, as does retraction immediately. Only the first post-idle window uses the 1.5 s short-window gate. See [protection](PROTECTION.md) for baseline and sample quality.

## Extrusion-force model

For each tool, assign the distance-weighted E speed to one bin with edges 1, 2, 4, 7 mm/s. Maintain a bounded FIFO of admitted window features for each bin; default capacity 16 and count maturity 5. No interpolation across neighboring bins. The model represents statistical force versus E speed, not an analytical temperature/flow/pressure model. Use population standard deviation.

$$\mu_b=\frac1m\sum_{j=1}^{m}x_j,\qquad \sigma_b=\sqrt{\frac1m\sum_{j=1}^{m}(x_j-\mu_b)^2}$$

Before model updates, existing mature speed-bin and global runout references gate admission. Once mature, only normal windows at or above 90% of that reference's mean are admitted. HIGH is scored after the speed-bin update (including a newly matured bin); global LOW then uses pre-update global statistics before global admission. An immature global history learns but does not directly trip LOW. Initial admission depends on valid, supervised healthy data and applicable cross-reference gates; five samples does not prove convergence. No independent acceleration, corner, layer or rebound features are implemented.

## Learning and persistence lifecycle

![Model admission, validation and persistence](media/en/force-model-flow.svg)

Each tool has a separate global history for LOW. Before updates, a mature bin must classify NONE and a mature global reference must not classify LOW. Mature histories admit normal levels at or above 90% of their mean. Unlearned data are not independently proven healthy. Restored speed bin: NONE and |x−μ| ≤ max(3σ, δ, 0.15μ). Restored global reference uses known-bin consistency when available, otherwise its own tolerance, and must not be LOW. Three consecutive matching windows validate; persistent mismatch at confirm_windows can pause instead of relearning. Learning freezes while relevant references are pending.

Schema 1 snapshots store fingerprint, saved_at and per-tool histories. Default filename ~/printer_data/config/filament_force_model.json; non-default profile appends the first 24 SHA-256 hex digits before the extension. Mature references restore pending validation; immature histories reset. Missing, invalid or incompatible models start fresh. Detached reactor snapshots use a single writer, temporary file, fsync, atomic replace and Linux directory fsync. Default periodic checkpoint 60 s; maturity and job-end checkpoints. Failures retain dirty state and report status. Fault latch and recovery state are not persisted; Z ledger is independent.

Fingerprint covers profile, sensor, extruder, speed bins, history, sampling, baseline and statistical score parameters. Some runtime SET changes rebuild history; CFG mismatch can reject the stored fingerprint. Change profile after material, nozzle, temperature, PA or sensor mounting/calibration changes. Never reset a pending fault.

```ini
speed_bins: 1.0, 2.0, 4.0, 7.0
history_n: 16
min_learn_windows: 5
model_persistence: True
model_profile: default
model_file: ~/printer_data/config/filament_force_model.json
model_save_interval: 60.0
debug_log: False
quiet: False
```

Merge into [filament_force]. FILAMENT_FORCE_QUERY reports model_state, model_save, model_save_error, pending_validation, learned and windows; FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0 enables runtime details.

[Configuration](CONFIGURATION.md) · [Jam detection](JAM_DETECTION.md) · [Runout](RUNOUT_DETECTION.md)
