# Complete algorithm

English | [简体中文](ALGORITHM.zh-CN.md) · [Home](../README.md) · [System architecture](ARCHITECTURE.md)

> Integrated v0.2 runtime, baseline main 8a13bc04. Equations, parameters and state transitions describe implemented behavior. Values and figures are illustrative, not hardware validation.

## 1. Overall design

There are exactly two primary jam algorithms: absolute-force dwell and adaptive statistical HIGH. Statistical LOW identifies feed loss; restored-reference validation is a trust gate and conservative fault path. Independent protection addresses monitoring and execution safety. Active presence checking, secondary free-air diagnosis and recovery verification are distinct stages.

![Complete operating flow](media/en/system-lifecycle.svg)

Absolute force advances on eligible raw samples, statistics on completed forward-E windows, and independent protection on a host timer. These paths do not wait for one another. Optional diagnosis and recovery follow an acknowledged fault pause. Acknowledged resume is not verified recovery.

## 2. Inputs and stationary baseline

Inputs: calibrated force $F_i$, MCU sample timestamp $t_i$, host monotonic time $u_j$, commanded past extruder position $E_j$, tool and job context. Code units g are mass-equivalent gram-force (gf), not raw ADC counts. E is commanded filament travel, not XY travel or measured melt flow.

Samples must be finite and strictly time-increasing. When estimated MCU print time is available, its difference from sample time must lie within $[-0.1,\text{sample\_max\_age\_s}]$ s (default maximum age 1 s). Host delivery age uses the host clock, not direct subtraction of MCU time.

Normal monitoring obtains an idle-confirmed baseline before the first valid forward E after arming. At least 5 samples, default duration 0.15 s, span at most 100 gf and adjacent gap at most 0.1 s are required:

$$F_0=\frac{1}{n_0}\sum_{i=1}^{n_0}F_i,\qquad \max(F_i)-\min(F_i)\le B_0$$

Lock the baseline; do not retare with extrusion load. No invented zero reference. After eligible feed starts, missing baseline times out to protection (default 3 s). Arming/tool changes clear the reference as required; automatic recovery can retain its freshly qualified baseline.

## 3. Absolute-force path

$$A_i=|F_i-F_0|,\qquad A_i\ge F_{\max}$$

With eligible monitoring, locked baseline, prior valid forward E and no pending fault, the first qualifying over-limit sample starts dwell. Trip JAM when $t_i-t_a\ge T_d$. Below-limit, ineligible observations or excess sample gaps interrupt evidence. Default $F_{\max}=4000$ gf, $T_d=0.15$ s, gap 0.05 s. Qualify physical sensor/drive/hotend capacity first.

This path uses raw force, not the moving mean, a completed E window or mature model. After prior forward E it need not coincide with positive instantaneous E. Special calibration, presence check, suppression and diagnosis have separate gates. Disabling statistical HIGH does not disable hard force. The hard source requests a host pause, not a real-time hardware stop.

## 4. Statistical path: effective feed and features

### 4.1 Effective E

Default past-E polling is 250 ms. Define $\Delta E_j=E_j-E_{j-1}$, $\Delta u_j=\max(u_j-u_{j-1},10^{-6})$ and outstanding retract debt $q$:

$$
(\Delta E_j^+,q_j)=
\begin{cases}
(0,q_{j-1}-\Delta E_j), & \Delta E_j<0\\
(\max(0,\Delta E_j-q_{j-1}),\max(0,q_{j-1}-\Delta E_j)), & \Delta E_j\ge0
\end{cases}
$$

Retraction resets the partial window; matching unretraction is excluded. Effective $v_j=\Delta E_j^+/\Delta u_j$ below 0.5 mm/s is idle. Idle longer than 0.3 s clears a partial window. Only the first completed post-idle window shorter than 1.5 s is skipped for statistical learning/scoring; continuous extrusion is not skipped merely for short duration.

### 4.2 Distinct windows

![Filter, E window and model history](media/jam-windows.svg)

Within the active E window, trailing sample-time mean:

$$R_i=\frac{1}{n_i}\sum_{t_i-T_r\le t_j\le t_i}F_j,\qquad T_r=0.05\ \mathrm{s}$$

The filter buffer resets with the E window. Completion at $L_E=7$ mm yields

$$S_k=\sum_{j\in k}\Delta E_j^+\ge L_E$$

$$x_k=\frac{1}{N_k}\sum_{i\in k}|R_i-F_0|,\qquad \bar v_k=\frac{\sum_{j\in k}v_j\Delta E_j^+}{\sum_{j\in k}\Delta E_j^+}$$

Adjacent E windows do not overlap; overshoot is discarded. Velocity is distance-weighted commanded E speed. Boundaries are host-polled, not exact synchronized melt-flow measurements.

Quality: $N_k\ge5$, maximum sample gap at most 0.05 s, and sample span plus poll interval plus maximum sample age at least measured E-window duration. Invalid windows clear anomaly, recovery and restored-reference evidence; consecutive invalid windows reaching confirmation count request protection. Empty windows do not emit features. Skipped/invalid is not healthy evidence.

| Structure | Default | Purpose |
|---|---|---|
| Trailing time filter | 50 ms | Smooth each sample |
| Forward-E window | 7 mm | One feature and speed |
| Model FIFO | 16 admitted features | Rolling statistics |
| Confirmation | 3 observations | Trigger evidence, not a fixed-time window |

## 5. Adaptive force model

Separate books per tool. Assign $\bar v_k$ to hard speed bins with edges 1, 2, 4, 7 mm/s (five bins); no interpolation. Each bin keeps up to 16 admitted features, mature by count at 5. Each tool also has a global history for LOW, not a cross-speed jam upper bound.

![Speed bins and reference](media/en/04-bins.svg)

For any history $\mathcal H=(x_1,\ldots,x_m)$,

$$\mu=\frac1m\sum_{j=1}^{m}x_j,\qquad \sigma=\sqrt{\frac1m\sum_{j=1}^{m}(x_j-\mu)^2}$$

Population standard deviation; statistical mapping, not a constitutive melt model. Count maturity is neither convergence nor proof of healthy training data.

**Admission and order:** score pre-update mature speed/global references. A mature speed bin must be NONE and a mature global reference must not be LOW, otherwise freeze both histories. A mature individual history admits only its own NONE with $x_k\ge0.9\mu$; immature histories admit subject to gates. Update the speed bin, score HIGH using its post-update statistics, then score LOW against pre-update global statistics and admit global data. A newly mature speed bin can score in the current observation; the global immature branch learns without a LOW trip.

**Restart validation:** persist models with profile and configuration fingerprint. Restored mature references remain pending; tolerance is

$$\varepsilon=\max(3\sigma,\delta,0.15\mu)$$

Speed reference requires NONE and $|x_k-\mu|\le\varepsilon$. Global reference prefers consistency with a mature speed bin, otherwise its own tolerance, and must not be LOW. Freeze learning while relevant references are pending; three consecutive all-relevant matches without a trip validate each reference. Persistent mismatch reaching confirmation count can conservatively JAM; ordinary HIGH/LOW trips take precedence. A model_validation fault is not auto-recoverable; persistent mismatch protection can trip even with statistical HIGH disabled.

Detached snapshots and atomic JSON persistence preserve compatible references; missing/incompatible/immature references learn under normal gates. Change and qualify profile for material, nozzle, temperature, PA, mounting or calibration changes. Do not RESET an unresolved fault. See [force model](FORCE_MODEL.md).

## 6. Statistical HIGH and LOW

For a selected reference,

$$\sigma_{\mathrm{eff}}=\max(\sigma,\delta,0.08|\mu|),\qquad H=\mu+\max(k_\sigma\sigma_{\mathrm{eff}},0.5\delta)$$

$$D=\min(r\mu,D_{\max}),\qquad z=\frac{x_k-\mu}{\sigma_{\mathrm{eff}}}$$

Defaults: $k_\sigma=4$, $\delta=15$ gf, $r=0.35$, $D_{\max}=80$ gf. LOW is disabled below the mean floor. The general scoring routine checks LOW first:

$$
c(x_k)=
\begin{cases}
\mathrm{LOW}, & \mu\ge\delta\ \land\ x_k\le D\\
\mathrm{HIGH}, & x_k>H\\
\mathrm{NONE}, & \text{otherwise}
\end{cases}
$$

![Statistical bounds](media/force-bands.svg)

Speed-bin HIGH supplies jam evidence; global LOW supplies runout evidence. They share features but not references, counters or outputs. Bin LOW does not directly trip runout, and global HIGH does not directly trip jam; classifications still gate learning.

Independent per-tool HIGH and LOW confirmation counts. For an eligible corresponding score, target anomaly increments; non-target classification clears the count. Default 3 confirmations trip. Two healthy observations clear the suspect flag, although the first valid non-target classification already clears the anomaly count. Short windows skip; unlearned HIGH does not score or clear prior HIGH evidence. Adjacent eligible statistical observations more than 30 s apart or time reversal expire evidence; invalid windows clear it. This is an inter-observation gap, not a total lookback window. If ordinary HIGH and LOW trips coincide in a single observation, HIGH wins; restored mismatch adds conservative JAM only in the absence of an ordinary trip.

Ideal continuous constant-speed confirmation:

$$T_{\mathrm{confirm}}\approx N_c\frac{L_E}{v_E}$$

| Commanded E speed (mm/s) | Ideal three-window time (s) |
|---:|---:|
| 0.5 | 42 |
| 1 | 21 |
| 2 | 10.5 |
| 4 | 5.25 |
| 7 | 3 |

Assumes a mature reference, full anomalous windows and eligibility. Partial windows, polling, skipped transients, sampling and scheduling change latency. No minute-long rebound count, fixed-duration aggregate jam window, or explicit acceleration/temperature compensation is implemented.

## 7. Protection, first-stage decisions and actions

A default 250 ms independent watchdog checks actual printing: stale stream (2 s), unavailable baseline after eligible feed (3 s), bypassed fault pause, unresolved Z ledger and repeated invalid windows can request protection pause. Failed acknowledgement or expired pause deadline may escalate to host shutdown. Acknowledged pauses and explicit toolchange suppression follow lifecycle gates. Sensor faults are not normal jam evidence or auto-recovery candidates.

| Decision | Local action |
|---|---|
| hard / band HIGH | Capture context and optional trace; own and acknowledge fault pause; jam preparation |
| model_validation | Conservative pause; optional diagnosis, no auto resume |
| Global LOW | Separate runout template and fault pause; repair manually |
| Protection fault | Independent pause, escalate if required |
| No trip | Continue monitoring; train only admitted windows |

Telemetry is best effort, not an action or clearance acknowledgement. A manual module pause does not fabricate JAM; native pauses are not claimed.

The active presence command is separate: with post-retract force $F_1$, deretract peak $F_p$ and final $F_2$,

$$\max(|F_p-F_1|,|F_2-F_1|)\ge F_{\mathrm{spike}}$$

Default 50 gf. It is a presence heuristic, not a continuous runout trip or proof of flow; qualify motion and temperature.

## 8. Secondary free-air diagnosis

After acknowledged JAM pause, execute preparation; the default does not move or grant clearance. Explicit enable and verified clearance, same tool, extrusion-ready temperature and positive calibrated cap are mandatory. Actual and target temperature must each be within 10 °C of the original positive target. Manual diagnosis does not request recovery by default; automatic diagnosis needs explicit authorization. One attempt per incident; a new retry is a new attempt.

![Free-air physical interpretation](media/en/06-free-air.svg)

With diagnosis speed $v_d$ and minimum pulse length $l_{\min}$,

$$l_d=\max(l_{\min},0.5v_d),\qquad T_p=l_d/v_d$$

Default 3 mm/s, 0.5 mm minimum, 3 pulses; actual 1.5 mm each and nominal 0.5 s. Optional matching is bounded by configured speed. Stationary 0.8 s median baseline $F_{\mathrm{idle}}$ requires complete coverage and stable span (default 30 gf).

![Pulse timing](media/en/07-pulses.svg)

For nominal pulse interval $[a_j,b_j]$, middle 60% sample set $\mathcal I_j$ supplies the mean; all captured samples are checked for peak limit:

$$m_j=\frac1{|\mathcal I_j|}\sum_{i\in\mathcal I_j}|F_i-F_{\mathrm{idle}}|,\qquad p_j=\max_{\mathrm{captured}}|F_i-F_{\mathrm{idle}}|$$

Full interval and middle interval each need at least 5 points, finite increasing timestamps, bounded adjacent and edge gaps (default 0.05 s); middle also spans the first/last quarter regions. Middle coverage alone is insufficient. Actual motion is planner-dependent.

Cap $F_{\mathrm{cap}}=\min(\text{diagnostic\_force\_limit},F_{\max})>0$. Captured force at/above cap after baseline established takes precedence, stops later pulses, and requests host shutdown by default.

Prefer mature usable diagnosis-bin reference: finite $\mu>\delta>0,\sigma\ge0,k_\sigma>0$. Set $L_d=\max(\delta,D)$, $U_d=H$, requiring $0<L_d<U_d<F_{\mathrm{cap}}$. Do not clamp HIGH into a safe band. Fallback manual bounds classify only, never authorize automatic recovery.

| Result (priority order) | Condition | Action |
|---|---|---|
| force_limit | Captured cap hit | Stop further pulses; default shutdown request |
| inconclusive | Missing pulses, invalid bounds/coverage | Remain paused |
| restriction_suspected | All $m_j>U_d$ | Confirmed-jam action; remain paused |
| low_force | All $m_j<L_d$ | Remain paused |
| flow_compatible | All $L_d\le m_j\le U_d$ | Await eligibility |
| inconclusive | Other mixed results | Remain paused |

Compatibility is not proof of flow. Model-matched eligibility requires trusted diagnosis/incident references and positive incident speed. Diagnosis at least incident speed can cross trusted bins; slower speed requires same bin and at least 80% incident speed. Short pulses and print-window statistics are not equivalent; qualify this engineering assumption. No independent free-air model learning.

## 9. Recovery decision and first-layer correction

Automatic recovery must be requested and enabled, compatible and matched, eligible hard/band source (hard during verification is not auto-recoverable), acknowledged owned pause, same tool/temperature, known layer, trusted reference, qualified resume hook and available budget. Model mismatch, runout, protection and unknown layer cannot auto resume.

Later layers never adjust Z; ordinary consecutive budget defaults to 2. Layer 1 requires explicit layer=1, homed original Z within 0–0.60 mm, enabled correction, all diagnostic means at most default 2000 gf, cooldown, budget and safe coordinates. Disabled first-layer correction does not fall back to ordinary resume.

$$\Delta Z=s_z=0.02\ \mathrm{mm},\qquad Z_{\mathrm{sum}}+\Delta Z\le Z_{\max}=0.06\ \mathrm{mm}$$

Default at most 3 adjustments and 10 s cooldown. Verify positive direction increases physical gap. Fixed step is not a fitted force-to-gap controller. After preparation drain motion, qualify fresh stationary baseline over 0.8 s with 0.25 s delivery allowance, unchanged context/position, no cap and baseline drift within configured span. For layer 1 stage persistent ledger before shifting saved pause-state base/homing/last Z entries, preserving logical position; commit only after verifying actual recovered origin. Uncertain transactions refuse automatic recovery or require reconciliation. Automatic attempts count before preparation; job total defaults to 10 including layer 1.

![Bounded first-layer correction](media/en/08-z-feedback.svg)

## 10. Post-resume verification and retries

After automatic acknowledgement enter dedicated verification with learning frozen. Continue eligible E windows scored against trusted speed-bin reference; mature global LOW overrides the classification when detected. Missing/pending reference or invalid quality clears evidence; short windows skip. NONE increments healthy and clears bad; either HIGH or LOW increments bad and clears healthy. Nonpositive or over-30 s interval clears evidence. Layer 1 needs 2 consecutive NONE, ordinary 3. Independent timeout defaults to 60 s, even without completed windows. Hard force and watchdog remain active.

At the bad-count threshold (default 3), only current HIGH with budget can retry. Layer 1 additionally requires same speed bin, speed within ±20% of incident speed, prior $z_{\mathrm{before}}>0$, and

$$z_{\mathrm{after}}\le (1-\eta)z_{\mathrm{before}},\qquad \eta=0.15$$

Then return to a fresh fault pause and diagnosis. Initial hard source has no comparable before_z and cannot use this rule for repeated first-layer adjustment. LOW, insufficient improvement/budget and timeout hold or re-enter pause. Hard during verification can enter diagnosis but not automatic recovery. Sustained healthy operation (default 60 s and at least 3 eligible healthy windows) resets consecutive budgets only, not job totals or Z budget.

Manual recovery after repair requires the module-owned acknowledged pause; protection requires fresh samples; unresolved Z transactions block resume. Acknowledged manual resume returns directly to supervised monitoring, not dedicated automatic verification, and does not reset automatic budgets. Native PAUSE/RESUME remain separate. Shutdown, cancel and job end exit the job; a persistent coordinate ledger protects safety, not cross-restart resume.

![Fault lifecycle state machine](media/en/09-fsm.svg)

## 11. Configuration and boundaries

| Logical group | Key options |
|---|---|
| Sample / baseline | sensor, sample_max_age_s, baseline_time, baseline_max_span_g, baseline_timeout_s, sensor_timeout_s |
| Features | rolling_window, detection_length, poll_interval_ms, min_e_speed, idle_reset_s, min_learn_s, window_min_samples, window_max_sample_gap_s |
| Model / scoring | speed_bins, history_n, min_learn_windows, model_profile, model_persistence, high_sigma, min_delta_g, drop_ratio, runout_max_level_g, confirm_windows, confirm_max_gap_s |
| Hard force | oh_shit_force, jam_dwell_s, continuous_detection, sigma_jam (statistical HIGH only) |
| Diagnosis | diagnostic_enabled, diagnostic_auto, diagnostic_speed, diagnostic_pulse_mm, diagnostic_pulses, diagnostic_force_limit and quality/reference options |
| Recovery / protection | auto_resume_enabled, auto_resume_max_attempts, auto_resume_job_max_attempts, recovery_verify_timeout, first_layer_z_enabled and Z/verification options |

All belong to the same [filament_force] section, not independent CFG sections. See [configuration](CONFIGURATION.md) for authoritative defaults and constraints and [user guide](USER_GUIDE.md) for status/log interpretation.

The implemented baseline, speed bins, filtering and gates mitigate some operating effects, but do not model temperature, acceleration, corners, first-layer gap or material moisture independently. Force inference cannot uniquely distinguish nozzle restriction, slipping feed, inertia or print contact. Real hardware must qualify limits, false trips, latency, diagnostic matching and coordinates; host protection is not a hardware interlock.

## 12. Specialized and source references

[Architecture](ARCHITECTURE.md) · [Force model](FORCE_MODEL.md) · [Jam detection](JAM_DETECTION.md) · [Runout](RUNOUT_DETECTION.md) · [Diagnosis](DIAGNOSTIC.md) · [Recovery](RECOVERY.md) · [Protection](PROTECTION.md) · [Events](EVENTS.md) · [Testing](TESTING.md)

| Stage | Source |
|---|---|
| Samples, features, absolute force | [signal_core](../src/filament_force/signal_core.py), [protection](../src/filament_force/protection.py), [protection_controller](../src/filament_force/protection_controller.py) |
| Model, learning, scoring, confirmation | [force_model](../src/filament_force/force_model.py), [learning_policy](../src/filament_force/learning_policy.py), [band_detection](../src/filament_force/band_detection.py), [confirmation](../src/filament_force/confirmation.py), [detection_pipeline](../src/filament_force/detection_pipeline.py) |
| Diagnosis and action | [free_air](../src/filament_force/free_air.py), [diagnostic_controller](../src/filament_force/diagnostic_controller.py), [fault_controller](../src/filament_force/fault_controller.py) |
| Recovery and correction | [recovery](../src/filament_force/recovery.py), [recovery_controller](../src/filament_force/recovery_controller.py), [first_layer](../src/filament_force/first_layer.py), [z_transaction](../src/filament_force/z_transaction.py) |
| Host scheduling and model persistence | [filament_force](../src/filament_force/filament_force.py), [model_lifecycle](../src/filament_force/model_lifecycle.py) |
