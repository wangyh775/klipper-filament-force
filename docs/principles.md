# Extrusion-force detection and recovery principles

[简体中文](principles.zh-CN.md) | English

The two primary jam algorithms and distinct time-filter, E-window, model-history and confirmation structures are detailed in [First-stage jam detection algorithms and configuration](JAM_DETECTION.md).

This guide describes implemented v0.2 candidate algorithms, not future features. All diagrams are schematic; the curve is synthetic. Host protection is not a substitute for hardware interlocks.

## 1. Architecture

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

Pure algorithms are independent; execution controllers still share a Klippy host. Moonraker forwarding is optional and independent of local protection.

## 2. Force signal and window

Measured force includes preload, extrusion resistance, inertia, contact and vibration. With stationary reference F0, moving mean force and n samples in a forward-E distance window, the statistic is:

$$L=\frac{1}{n}\sum_{i=1}^{n}|\bar F_i-F_0|$$

Retract and matching unretract are excluded; long idle clears partial windows. Sample count, coverage and gap must qualify. Short first windows after idle skip scoring and learning. No independent layer, corner or acceleration learning gate exists.

## 3. Learning and statistical detection

Assign by tool and E speed (default boundaries 1, 2, 4, 7 mm/s). Each rolling reference stores up to 16 windows, mature at 5. Global reference handles LOW; no interpolation between speed bins. Population mean and standard deviation:

$$\mu=\frac{1}{N}\sum_j L_j,\qquad \sigma=\sqrt{\frac{1}{N}\sum_j(L_j-\mu)^2}$$

$$\sigma_{eff}=\max(\sigma,\delta,0.08|\mu|)$$

$$H=\mu+\max(k\sigma_{eff},0.5\delta),\quad D=\min(r\mu,D_{max})$$

k = high_sigma, δ = min_delta_g, r = drop_ratio, Dmax = runout_max_level_g. HIGH: speed-bin L > H. LOW: global L ≤ D with μ ≥ δ. Three eligible consecutive abnormal windows confirm by default. Hard-force protection independently evaluates instantaneous absolute baseline difference with eligible dwell (default 0.15 s); sample gaps break dwell evidence.

![Synthetic force bands (not measured)](media/force-bands.svg)

For illustration only, both means are 500 g and deviations 20 g: effective deviation 40 g, HIGH 660 g, LOW 80 g. Real references differ.

```mermaid
flowchart TD
 A["Qualified forward E window"] --> B{"Short bead or invalid value?"}
 B -->|yes| S["Skip scoring and learning"]
 B -->|no| C["Restored validation and pre-update cross-reference gate"]
 C --> D["Update speed bin if admitted"]
 D --> H["HIGH score against updated bin"]
 H --> L["Global LOW score and update"]
 L --> K{"Confirmed anomaly or persistent mismatch?"}
 K -->|yes| F["Fault pause"]
 K -->|no| A
```

Pre-update cross-reference gates prevent one reference training on the other's fault. Mature histories admit normal levels ≥ 90% of their mean. HIGH uses the updated bin, LOW uses global history. Short windows do not advance confirmation. Long gaps expire evidence. Restored references freeze learning until three matching windows; persistent mismatch pauses. Initial learning still requires healthy supervised printing; count maturity is not convergence.

## 4. Diagnosis, recovery and coordinate transaction

```mermaid
flowchart TD
 A["HIGH / hard force / model mismatch"] --> B["Acknowledge fault pause"]
 B --> C{"Explicit safe clearance?"}
 C -->|no| X["Stay paused; inspect"]
 C -->|yes| D["Baseline and 2–3 extrusion pulses"]
 D --> E{"Diagnosis"}
 E -->|repeated high| F["CONFIRMED_JAM"]
 F --> X
 E -->|low, mixed, missing, cap| X
 E -->|flow compatible| G{"Recovery authorized and all gates passed?"}
 G -->|no| X
 G -->|yes| H{"Explicit layer 1?"}
 H -->|yes| I["Bounded Z transaction"]
 H -->|other known layer| J["No Z change"]
 I --> K["Resume and acknowledge"]
 J --> K
 K --> L["Freeze learning; verify healthy windows"]
 L -->|pass| M["MONITORING"]
 L -->|fail| X
 L -->|bounded retry| B
```

Healthy free-air force is not proof of actual flow. Diagnosis and automatic recovery are off by default. Require measured safe cap, explicit clearance, validated references, same tool/temperature and compatible hooks. Verification freezes learning; default healthy windows: two for layer 1, three otherwise.

```mermaid
flowchart TD
 A["Check PAUSE_STATE and Z limits"] --> B["Persist correction intent"]
 B --> C["Stage corrected coordinates"]
 C --> D["Execute resume; read actual origin"]
 D -->|expected origin| E["Commit ledger and counters"]
 D -->|old origin and unchanged state| F["Rollback"]
 D -->|ambiguous| G["Uncertain: manual reconciliation"]
```

Default step 0.02 mm, max three and 0.06 mm total. Verify positive gap direction. The ledger is separate from model files; unresolved previous-process records require manual reconciliation.

## 5. Validation and limits

Candidate 0ef48ecf passed 218 automated tests including 14 differential cases. Actual printer validation remains outstanding. No rebound detector, multivariate model or MPC is implemented.

[Configuration](CONFIGURATION.md) · [Diagnosis](diagnostic-recovery.md) · [Architecture](algorithm-boundaries.md) · [H validation](H_VALIDATION.md)
