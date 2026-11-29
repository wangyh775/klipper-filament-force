# Free-air fault diagnosis

English | [简体中文](DIAGNOSTIC.zh-CN.md) · [Home](../README.md) · [System architecture](ARCHITECTURE.md)

> Current v0.2 implementation. Diagrams are schematic; hardware qualification is outstanding.

## Purpose and preparation

Diagnosis follows an acknowledged module-owned fault pause. Hard-force, statistical HIGH and persistent restored-model mismatch enter the same JAM workflow. It is not a first-stage detector. Safe clearance is mandatory; the default preparation hook does not move or grant clearance.

![Fig. 5. Both jam sources share one diagnosis path.](media/en/05-strategies.svg)

*Fig. 5. Both jam sources share one diagnosis path.*
Core pauses before the weak preparation hook `FILAMENT_FORCE_JAM_ACTION`. Custom hook receives TOOL, SOURCE, FORCE_G, E_SPEED, TARGET, FIRST_LAYER. Only after a safe machine-specific park and M400 may it issue `FILAMENT_FORCE_DIAG_READY CLEARANCE=1`. Default grants no clearance. `FILAMENT_FORCE_CONFIRMED_JAM_ACTION` handles repeated high free-air resistance and defaults to a paused message; adds DIAG_MEAN_G, DIAG_PEAK_G, RESULT. Runout remains separate.

![Fig. 6. Physical interpretation; not proof of flow.](media/en/06-free-air.svg)

*Fig. 6. Physical interpretation; not proof of flow.*
![Fig. 7. Nominal pulse timing; not measured data.](media/en/07-pulses.svg)

*Fig. 7. Nominal pulse timing; not measured data.*
Default speed 3 mm/s, optional matching caps incident speed at configured speed. Actual E length max(configured minimum, v×0.5 s), default 1.5 mm ×3. Idle median reference from 0.8 s, at least five samples and max span 30 gf by default. Score middle 60% of nominal move, with coverage checks; mean absolute force relative to reference. Peak cap = min(diagnostic_force_limit, oh_shit_force); stops subsequent pulses and requests host shutdown by default, without guaranteeing immediate cancellation of queued motion. All means high → restriction_suspected; all low → low_force; all within bounds → flow_compatible; mixed/missing/invalid → inconclusive; limit → force_limit. Learned reference of diagnostic bin preferred, manual bounds fallback cannot authorize automatic resume. At/above incident speed may cross bins only with trusted references; slower test requires same bin and ≥80% incident speed. No independent free-air learning. A positive diagnosis does not prove flow; higher-speed cross-bin assumption requires hardware validation.

## Pulse measurement and reference

For pulse j, mean m_j = average(|Fᵢ−F_idle|) over the middle 60% of the nominal interval; peak p_j is the maximum absolute deviation of captured pulse samples. A usable learned reference requires finite μ,σ, μ > min_delta_g > 0, σ ≥ 0 and high_sigma > 0. The diagnostic lower bound is max(min_delta_g, L_low); require 0 < lower < H < cap, without clamping H. Otherwise manual bounds may classify, but cannot authorize automatic recovery. The short-pulse statistic is not equivalent to the rolling printing statistic; cross-bin qualification is an empirical engineering assumption. Baseline is 0.8 s, nominal pulse at least 0.5 s, M400 and 0.3 s wait per pulse. Actual motion timing is planner-dependent.


With diagnosis speed $v_d$, configured minimum pulse length $l_{\min}$, nominal pulse interval $[a_j,b_j]$ and its middle sample set $\mathcal I_j$:

$l_d=\max(l_{\min},0.5v_d),\qquad T_p=l_d/v_d$

$m_j=\frac1{|\mathcal I_j|}\sum_{i\in\mathcal I_j}|F_i-F_{\mathrm{idle}}|,\qquad p_j=\max_{\mathrm{captured}}|F_i-F_{\mathrm{idle}}|$

$F_{\mathrm{cap}}=\min(\text{diagnostic\_force\_limit},F_{\max}),\qquad L_d=\max(\delta,D),\quad U_d=H$

Here $D$ and $H$ are reference LOW and HIGH bounds (see [runout](RUNOUT_DETECTION.md) and [jam detection](JAM_DETECTION.md)). A model range requires $0<L_d<U_d<F_{\mathrm{cap}}$. All means strictly above $U_d$ indicate high resistance; all strictly below $L_d$ indicate low force; all in the closed interval $[L_d,U_d]$ are compatible. Mixed results are inconclusive. Peak safety cap takes precedence. Diagnosis additionally requires the same tool, extrusion-ready heater, and actual and target temperatures each within 10 °C of the original positive target.

## Configuration and operation

```ini
# Within [filament_force]; defaults, not safe machine-specific values
diagnostic_enabled: False
diagnostic_auto: False
diagnostic_match_speed: False
diagnostic_speed: 3.0
diagnostic_pulse_mm: 0.5
diagnostic_pulses: 3
diagnostic_baseline_span: 30.0
diagnostic_max_sample_gap_s: 0.05
diagnostic_force_limit: 0
diagnostic_force_min: 0
diagnostic_force_max: 0
diagnostic_shutdown_on_limit: True
```

Enable only after qualifying a positive safe force cap, temperature and motion. After an acknowledged fault pause and verified safe park, manual diagnosis uses `FILAMENT_FORCE_DIAGNOSE CLEARANCE=1`; it does not request recovery by default. Automatic diagnosis requires diagnostic_auto and the preparation macro's explicit `FILAMENT_FORCE_DIAG_READY CLEARANCE=1` after M400. Each incident permits one diagnostic attempt before a new retry. Full nominal pulse coverage, finite monotonic timestamps and bounded adjacent/edge gaps are required; the middle 60% alone is insufficient. Peak cap has priority over all classifications. A manual bound can classify but cannot authorize automatic recovery.

| Result | Meaning and response |
|---|---|
| restriction_suspected | All pulse means high; confirmed-jam hook, stay paused |
| flow_compatible | All within bounds; only eligible for further recovery gates |
| low_force | All below lower bound; remain paused |
| inconclusive | Mixed, missing or unusable reference; remain paused |
| force_limit | Safety cap; no further pulses, default host shutdown request |

A high force is not unique proof of nozzle clog; normal force is not proof of flow. No independent free-air learning, rebound detector or automatic PA adjustment.

[Recovery](RECOVERY.md) · [Configuration](CONFIGURATION.md) · [First-stage detection](JAM_DETECTION.md)
