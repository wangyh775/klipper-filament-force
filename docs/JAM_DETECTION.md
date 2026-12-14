# Base detection and first jam

[简体中文](JAM_DETECTION.zh-CN.md) | English · [Home](../README.md)

Monitoring combines calibrated force samples, commanded E travel and print context. It qualifies the tare and sample stream, then checks absolute force and statistical anomalies in parallel. A qualified jam is passed to online correction or the fault pause.

![Parallel absolute-force and statistical HIGH detectors](media/en/jam-detection-flow.svg)

## Hot tare and sample qualification

Sample timestamps must be finite and increasing. When MCU estimated print time is available, the plugin checks the sample age in that clock. The host watchdog uses its own clock. Hot tare checks sample count, coverage, adjacent gaps and force span; a completed E window has its own count, gap and coverage checks.

The arithmetic mean of qualified idle samples establishes the force reference:

$F_0=\frac1{n_0}\sum_{i=1}^{n_0} F_i,\qquad \max(F_i)-\min(F_i)\le B_0$

$B_0$ is baseline_max_span_g (default 100 gf). Lock the qualified hot reference in `PRINT_START` before the first positive print E. If estimated MCU print time is available, estimated time minus sample time must be within $[-0.1,\text{sample\_max\_age\_s}]$ s. Host delivery timing is independent; do not directly subtract the two clocks.

## Sampling, filtering and detection windows

### Distinguish the three windows and the confirmation counter

| Structure | Default | What advances it | Purpose |
|---|---|---|---|
| Sliding time filter | 0.05 s | Each incoming eligible force sample | Noise smoothing |
| Forward-E evaluation window | 7 mm | Accumulated commanded forward filament travel | One force feature / score per completed window |
| Rolling model history | 16 admitted levels | New admitted window for assigned bin | Adaptive mean and deviation |
| Consecutive anomaly confirmation | 3 | Eligible HIGH classification | Trigger a suspected jam |

The implementation is NOT a fixed-duration sliding jam decision window. No rule counts rebounds within the last 60 s or compares the average of a fixed one-minute interval against the model. confirm_max_gap_s (30 s) only expires old confirmation evidence across adjacent eligible observations; it is not a total lookback duration.

![Window comparison schematic](media/jam-windows.svg)

### Sliding force filter

$$R_i=\frac{1}{n_i}\sum_{t_i-T_r\le t_j\le t_i}F_j,\qquad T_r=0.05\,\mathrm{s}$$

The moving average advances at accepted sample timestamps within the active E window. The sample queue is cleared when that E window resets. This is not a continuous filter across window boundaries. At a hypothetical uniform 660 SPS, 50 ms corresponds to about 33 samples; actual counts depend on timestamp spacing and window start. It only smooths force; it does not directly trigger a jam.

### Distance-based force feature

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

Effective speed is $\Delta E_j^+/\max(u_j-u_{j-1},10^{-6})$, with host monotonic time $u_j$. Default speed below 0.5 mm/s is idle; idle over 0.3 s resets the partial window, as does retraction immediately. Only the first post-idle window uses the 1.5 s short-window gate. See protection for baseline and sample quality.

## Speed bins, learning and persistence

### Speed-bin references

For each tool, assign the distance-weighted E speed to one bin with edges 1, 2, 4, 7 mm/s. Maintain a bounded FIFO of admitted window features for each bin; default capacity 16 and count maturity 5. No interpolation across neighboring bins. The model represents statistical force versus E speed, not an analytical temperature/flow/pressure model. Use population standard deviation.

$$\mu_b=\frac1m\sum_{j=1}^{m}x_j,\qquad \sigma_b=\sqrt{\frac1m\sum_{j=1}^{m}(x_j-\mu_b)^2}$$

Before model updates, existing mature speed-bin and global runout references gate admission. Once mature, only normal windows at or above 90% of that reference's mean are admitted. HIGH is scored after the speed-bin update (including a newly matured bin); global LOW then uses pre-update global statistics before global admission. An immature global history learns but does not directly trip LOW. Initial admission depends on valid, supervised healthy data and applicable cross-reference gates; five samples does not prove convergence. No independent acceleration, corner, layer or rebound features are implemented.

### Learning and restore validation

![Model admission, validation and persistence](media/en/force-model-flow.svg)

Each tool has a separate global history for LOW. Before updates, a mature bin must classify NONE and a mature global reference must not classify LOW. Mature histories admit normal levels at or above 90% of their mean. Unlearned data are not independently proven healthy. Restored speed bin: NONE and |x−μ| ≤ max(3σ, δ, 0.15μ). Restored global reference uses known-bin consistency when available, otherwise its own tolerance, and must not be LOW. Three consecutive matching windows validate; a mismatch alone at confirm_windows produces a warning and does not trigger a jam. Confirmed speed-bin HIGH and global LOW still apply during validation. Learning freezes while relevant references are pending.

Schema 1 snapshots store fingerprint, saved_at and per-tool histories. Default filename ~/printer_data/config/filament_force_model.json; non-default profile appends the first 24 SHA-256 hex digits before the extension. Mature references restore pending validation; immature histories reset. Missing, invalid or incompatible models start fresh. Detached reactor snapshots use a single writer, temporary file, fsync, atomic replace and Linux directory fsync. Default periodic checkpoint 60 s; maturity and job-end checkpoints. Failures retain dirty state and report status. Fault latch and recovery state are not persisted; Z ledger is independent.

Fingerprint covers profile, sensor, extruder, speed bins, history, sampling, baseline and statistical score parameters. Some runtime SET changes rebuild history; CFG mismatch can reject the stored fingerprint. Change profile after material, nozzle, temperature, PA or sensor mounting/calibration changes. Never reset a pending fault.

## Absolute-force threshold and dwell

Let F(t) be the calibrated signed force and F0 the locked stationary baseline. The hard path evaluates the unfiltered absolute difference, independently of model maturity:

$$A(t)=|F(t)-F_0|,\qquad A(t)\ge F_{\max}$$

The first eligible exceedance starts a timer. Subsequent eligible samples must remain at or above the threshold until elapsed MCU sample time reaches jam_dwell_s. A below-threshold sample, invalid eligibility or excessive sample gap resets dwell. This is a continuous-duration threshold, not a moving mean or count of peaks. Requires armed monitoring, a locked baseline, prior eligible forward E and no pending fault; suppression and special routines gate this path. It does not require current E speed to be positive at every sample once forward E has been seen. The host requests a pause; it is not an MCU/drive emergency stop.

There is no separate hard-force enable switch. continuous_detection controls monitoring as a whole; sigma_jam only controls statistical HIGH confirmation. Never duplicate a SAVE_CONFIG oh_shit_force entry in an included CFG.

## HIGH score and consecutive confirmation

$$\sigma_{\mathrm{eff}}=\max(\sigma_b,\delta,0.08|\mu_b|)$$

$$H_b=\mu_b+\max(k\sigma_{\mathrm{eff}},0.5\delta),\qquad z=\frac{x_k-\mu_b}{\sigma_{\mathrm{eff}}}$$

HIGH requires x_k > H_b strictly (equality is not HIGH). Here k = high_sigma (4), δ = min_delta_g (15 g). Example: mean 500 g, population deviation 20 g gives effective deviation 40 g and threshold 660 g. This is a synthetic fixed-reference illustration; the live reference adapts.

![Synthetic statistical force thresholds](media/force-bands.svg)

A HIGH advances the tool-level streak, even across learned speed bins. A scored non-HIGH resets the anomaly streak immediately; recover_windows clears the suspect flag after that many healthy scores. Short-bead or unlearned-HIGH skips preserve the streak, neither advancing it nor proving health. A gap over 30 s between eligible observations, reversed time or an invalid qualified window resets evidence. Three HIGH scores trigger by default; there is no N-of-M voting or fixed time horizon. The global LOW path can independently trigger runout.

### Ideal decision latency

$$T_w\approx L_E/\bar v_E,\qquad T_{\mathrm{confirm}}\approx N_c L_E/\bar v_E$$

| E speed (mm/s) | One window (s) | Three windows (s) |
|---:|---:|---:|
| 0.5 | 14 | 42 |
| 1 | 7 | 21 |
| 2 | 3.5 | 10.5 |
| 4 | 1.75 | 5.25 |
| 7 | 1 | 3 |

Ideal continuous E motion, a trusted model, all windows valid and the anomaly starting at a window boundary. Actual latency also depends on partial windows, host polling, sample availability, skips, motion interruptions and scheduling; not a deadline. The 42 s row is compatible with a 30 s per-gap limit because each ideal interval is 14 s.

## Statistical LOW

Separate per-tool global model across E speeds; use qualified forward-E features, not speed-bin HIGH thresholds. A low force can mean runout, slipping feed or loss of load, not a unique cause.

$$D=\min(r\mu_g,D_{\max}),\qquad \mathrm{LOW}\iff \mu_g\ge\delta\ \land\ x_k\le D$$

Below mean floor δ, LOW is disabled. r=drop_ratio 0.35, Dmax=runout_max_level_g 80 g, δ=min_delta_g 15 g. At μg=500 g, D=80 g; a drop to 150 g alone is not LOW. Global history matures at 5 and holds 16. LOW uses pre-update reference. Default three eligible LOW classifications confirm; HIGH maps to NONE for the global confirmation and resets streak. Shared qualification, skips and gap rules apply. LOW also gates learning. Runout emits runout_detected, executes optional runout_gcode, requests fault pause, not auto JAM diagnosis/recovery.

![Global LOW detection](media/en/runout-detection-flow.svg)

## On-demand filament presence check

FILAMENT_FORCE_CHECK_SPIKE performs explicit retract/prime. Presence indicator: max(|Fpeak−F1|, |F2−F1|) ≥ probe_spike_g, where F1 is post-retract and F2 final. This is an active heuristic, not continuous rebound detection or proof of flow. It commands motion; use only after safe clearance, temperature and operator verification. FILAMENT_FORCE_TEST_RUNOUT is a separate supervised test.

## Independent protection

The host watchdog runs while monitoring is enabled and the printer is actually printing. Independent protection handles a stalled sample stream, invalid tare, repeated invalid windows, an unresolved coordinate ledger and a bypassed fault pause. It requests pause, and can escalate to host shutdown if the printer continues and pause cannot be confirmed under the protection policy. Generation checks isolate stale callbacks.

![Sampling watchdog and protection escalation](media/en/protection-flow.svg)

Protection operates independently of model maturity. Invalid evidence clears anomaly confirmation and freezes learning and recovery verification. After a protective pause, use the user guide to check the stream, tare and coordinate state.

[Architecture](ARCHITECTURE.md) · [Online Z correction](Z_ADJUSTMENT.md) · [Free-air diagnosis](DIAGNOSTIC.md) · [Reference](CONFIGURATION.md) · [User guide](USER_GUIDE.md)
