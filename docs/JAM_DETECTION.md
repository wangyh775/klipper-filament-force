# First-stage jam detection algorithms

English | [简体中文](JAM_DETECTION.zh-CN.md) · [Home](../README.md)

> Source baseline: main 8a13bc04. This document describes implemented behavior, not proposed changes. All diagrams and numeric force examples are synthetic. Defaults are not machine safety recommendations.

## 1. Scope and classification

There are two primary first-stage jam algorithms: hard-force threshold plus dwell, and adaptive statistical HIGH detection based on the extrusion-force model. They operate in parallel when eligible. Restored-model validation is an integrity gate and conservative fault path, not a third independent primary detector. LOW/runout, sensor health protection, free-air diagnosis and recovery verification have separate responsibilities.

```mermaid
flowchart TD
 A["Calibrated samples F(t)"] --> Q["Sampling validity / armed state / locked baseline"]
 Q --> H["Raw absolute force difference"]
 H --> D{"Threshold and continuous dwell?"}
 Q --> R["Trailing moving average: 50 ms"]
 R --> W["Non-overlapping forward-E windows: 7 mm"]
 E["Commanded E motion"] --> W
 W --> B["Qualified window: level and speed bin"]
 B --> M["Rolling model: last 16 admitted levels; mature at 5"]
 M --> S{"HIGH for 3 eligible windows?"}
 D -->|yes| J["Suspected jam: fault pause"]
 S -->|yes| J
 S -->|no| W
 J --> F["Optional free-air diagnosis / manual inspection"]
```

## 2. Absolute-force threshold and dwell

Let F(t) be the calibrated signed force and F0 the locked stationary baseline. The hard path evaluates the unfiltered absolute difference, independently of model maturity:

$$A(t)=|F(t)-F_0|,\qquad A(t)\ge F_{\max}$$

The first eligible exceedance starts a timer. Subsequent eligible samples must remain at or above the threshold until elapsed MCU sample time reaches jam_dwell_s. A below-threshold sample, invalid eligibility or excessive sample gap resets dwell. This is a continuous-duration threshold, not a moving mean or count of peaks. Requires armed monitoring, a locked baseline, prior eligible forward E and no pending fault; suppression and special routines gate this path. It does not require current E speed to be positive at every sample once forward E has been seen. The host requests a pause; it is not an MCU/drive emergency stop.

| Option | Default | Role |
|---|---|---|
| oh_shit_force | 4000 g | Absolute force limit; qualify on hardware |
| jam_dwell_s | 0.15 s | Continuous exceedance duration |
| window_max_sample_gap_s | 0.05 s | Break dwell across missing samples |

There is no separate hard-force enable switch. continuous_detection controls monitoring as a whole; sigma_jam only controls statistical HIGH confirmation. Never duplicate a SAVE_CONFIG oh_shit_force entry in an included CFG.

## 3. Adaptive statistical jam detection

### 3.1 Distinguish the three windows and the confirmation counter

| Structure | Default | What advances it | Purpose |
|---|---|---|---|
| Sliding time filter | 0.05 s | Each incoming eligible force sample | Noise smoothing |
| Forward-E evaluation window | 7 mm | Accumulated commanded forward filament travel | One force feature / score per completed window |
| Rolling model history | 16 admitted levels | New admitted window for assigned bin | Adaptive mean and deviation |
| Consecutive anomaly confirmation | 3 | Eligible HIGH classification | Trigger a suspected jam |

The implementation is NOT a fixed-duration sliding jam decision window. No rule counts rebounds within the last 60 s or compares the average of a fixed one-minute interval against the model. confirm_max_gap_s (30 s) only expires old confirmation evidence across adjacent eligible observations; it is not a total lookback duration.

![Window comparison schematic](media/jam-windows.svg)

### 3.2 Sliding force filter

$$R_i=\frac{1}{n_i}\sum_{t_i-T_r\le t_j\le t_i}F_j,\qquad T_r=0.05\,\mathrm{s}$$

The moving average advances at accepted sample timestamps within the active E window. The sample queue is cleared when that E window resets. This is not a continuous filter across window boundaries. At a hypothetical uniform 660 SPS, 50 ms corresponds to about 33 samples; actual counts depend on timestamp spacing and window start. It only smooths force; it does not directly trigger a jam.

### 3.3 Distance-based force feature

$$S_k=\sum_{j\in k}\Delta E_j^+\ge L_E,\qquad L_E=7\,\mathrm{mm}$$

$$x_k=\frac{1}{N_k}\sum_{i\in k}|R_i-F_0|,\qquad \bar v_k=\frac{\sum_{j\in k}v_j\Delta E_j^+}{\sum_{j\in k}\Delta E_j^+}$$

E means commanded filament travel, not XY path length or measured melt output. The host polls E at 250 ms by default. Once the accumulated eligible E distance reaches 7 mm, emit one feature and reset the entire accumulator; the overshoot is not carried forward. Successive completed evaluation windows are non-overlapping, not a sliding 7 mm window. Retract and matching unretract are excluded; long idle clears partial windows; the first post-idle window shorter than min_learn_s is skipped for both learning and scoring. Continuous extrusion is not skipped merely for a short duration. Sample count, gap and coverage must qualify; an empty window produces no score.

### 3.4 Extrusion-force model

For each tool, assign the distance-weighted E speed to one bin with edges 1, 2, 4, 7 mm/s. Maintain a bounded FIFO of admitted window features for each bin; default capacity 16 and count maturity 5. No interpolation across neighboring bins. The model represents statistical force versus E speed, not an analytical temperature/flow/pressure model. Use population standard deviation.

$$\mu_b=\frac1m\sum_{j=1}^{m}x_j,\qquad \sigma_b=\sqrt{\frac1m\sum_{j=1}^{m}(x_j-\mu_b)^2}$$

Before model updates, existing mature speed-bin and global runout references gate admission. Once mature, only normal windows at or above 90% of that reference's mean are admitted. HIGH is scored after the speed-bin update (including a newly matured bin); global LOW follows. Initial admission depends on valid, supervised healthy data and applicable cross-reference gates; five samples does not prove convergence. No independent acceleration, corner, layer or rebound features are implemented.

### 3.5 HIGH score and consecutive confirmation

$$\sigma_{\mathrm{eff}}=\max(\sigma_b,\delta,0.08|\mu_b|)$$

$$H_b=\mu_b+\max(k\sigma_{\mathrm{eff}},0.5\delta),\qquad z=\frac{x_k-\mu_b}{\sigma_{\mathrm{eff}}}$$

HIGH requires x_k > H_b strictly (equality is not HIGH). Here k = high_sigma (4), δ = min_delta_g (15 g). Example: mean 500 g, population deviation 20 g gives effective deviation 40 g and threshold 660 g. This is a synthetic fixed-reference illustration; the live reference adapts.

![Synthetic statistical force thresholds](media/force-bands.svg)

A HIGH advances the tool-level streak, even across learned speed bins. A scored non-HIGH resets the anomaly streak immediately; recover_windows clears the suspect flag after that many healthy scores. Short-bead or unlearned-HIGH skips preserve the streak, neither advancing it nor proving health. A gap over 30 s between eligible observations, reversed time or an invalid qualified window resets evidence. Three HIGH scores trigger by default; there is no N-of-M voting or fixed time horizon. The global LOW path can independently trigger runout.

### 3.6 Ideal decision latency

$$T_w\approx L_E/\bar v_E,\qquad T_{\mathrm{confirm}}\approx N_c L_E/\bar v_E$$

| E speed (mm/s) | One window (s) | Three windows (s) |
|---:|---:|---:|
| 0.5 | 14 | 42 |
| 1 | 7 | 21 |
| 2 | 3.5 | 10.5 |
| 4 | 1.75 | 5.25 |
| 7 | 1 | 3 |

Ideal continuous E motion, a trusted model, all windows valid and the anomaly starting at a window boundary. Actual latency also depends on partial windows, host polling, sample availability, skips, motion interruptions and scheduling; not a deadline. The 42 s row is compatible with a 30 s per-gap limit because each ideal interval is 14 s.

## 4. Configuration map

All keys belong to the existing [filament_force] section; the blocks below are logical groups, not separately supported CFG sections. Values are source defaults, not a replacement machine CFG.

```ini
# Common monitoring and signal gates
continuous_detection: True
sensor: load_cell_probe
extruder: extruder
baseline_time: 0.15
baseline_max_span_g: 100.0
baseline_timeout_s: 3.0
sensor_timeout_s: 2.0
sample_max_age_s: 1.0
window_max_sample_gap_s: 0.05
window_min_samples: 5

# Absolute force
#oh_shit_force: 4000.0  # qualify actual limit; avoid SAVE_CONFIG duplicate
jam_dwell_s: 0.15

# Statistical feature
rolling_window: 0.05
detection_length: 7.0
min_e_speed: 0.5
poll_interval_ms: 250
idle_reset_s: 0.3
min_learn_s: 1.5

# Statistical model
speed_bins: 1.0, 2.0, 4.0, 7.0
history_n: 16
min_learn_windows: 5
model_persistence: True
model_profile: default
model_save_interval: 60.0

# Statistical anomaly score and confirmation
sigma_jam: True
high_sigma: 4.0
min_delta_g: 15.0
confirm_windows: 3
confirm_max_gap_s: 30.0
recover_windows: 2

# Global LOW (runout; also learning gate)
drop_ratio: 0.35
runout_max_level_g: 80.0

# Logging
debug_log: False
quiet: False
```

In particular rolling_window controls smoothing, detection_length controls evaluation distance, history_n controls model memory, confirm_windows controls confirmation count. None independently configures a fixed time-based jam decision window. For debugging use FILAMENT_FORCE_SET DEBUG_LOG=1 QUIET=0 and FILAMENT_FORCE_QUERY. Inspect raw_g (feature, not raw ADC), mean_g, stdev_g, z, kind, streak, learned, skip; the trip log records source/reason. Runtime SET is not a persistent CFG change. Some sampling/model changes rebuild history; use a new model_profile after sensor mounting or calibration changes. Do not loosen safety limits solely to silence faults.

## 5. Other fault paths and limitations

Restored model: the relevant saved references are validated against eligible windows with a tolerance max(3σ, δ, 0.15μ) and classification gates. Three matching windows validate; persistent mismatch at confirm_windows can conservatively pause even when sigma_jam is off. Learning is frozen while the relevant references are pending. A trip during that phase is labelled model_validation by the adapter, including ordinary statistical trips; it is a source label, not proof of a distinct algorithm. Free-air diagnosis follows the pause and is optional; healthy free-air force is not proof of flow. Sensor watchdog and Z/recovery ownership are independent safety paths. No current last-minute rebound-count detector exists.

Source navigation: [signal_core.py](../src/filament_force/signal_core.py) · [protection_controller.py](../src/filament_force/protection_controller.py) · [protection.py](../src/filament_force/protection.py) · [force_model.py](../src/filament_force/force_model.py) · [band_detection.py](../src/filament_force/band_detection.py) · [detection_pipeline.py](../src/filament_force/detection_pipeline.py) · [confirmation.py](../src/filament_force/confirmation.py) · [filament_force.py](../src/filament_force/filament_force.py).

[Full configuration](CONFIGURATION.md) · [Recovery](diagnostic-recovery.md) · [Validation](H_VALIDATION.md)
