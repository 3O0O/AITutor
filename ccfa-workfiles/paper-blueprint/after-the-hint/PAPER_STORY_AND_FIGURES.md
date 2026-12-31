> 早期 GSM8K 研究存档。当前方法和实验排期见[交接说明](../../../HANDOFF_2026_12_31.md)。文中的原始档案和论文草稿由项目组另存。

# *After the Hint*: CCFA Story-Driven Paper Draft Skeleton & Experiment–Figure Blueprint

> **Venue Target**: ACL Main (CCF-A)
> **Status**: Living draft — verified G1 pilot numbers (`n = 40` GSM8K open families, blind-audited) populated; all Wave 4 and confirmatory entries marked `—` pending live execution.
> **Core Rule**: Every subsequent run exists strictly to fill one claim, figure, or table cell below.

---

## 1. Central Thesis & Positioning (Post-2026 Literature Audit)

### One-Sentence Scientific Question
Under matched student compute, identical tutor candidate pools, and a fixed disclosure-risk budget, can multi-step competing-risk forecasting of *independent problem solving* (`C`) versus *premature disclosure/assistance* (`L`/`A`) outperform myopic reranking (`B3`), pure disclosure gating (`Qwen K4 + Gate`), and simple selective non-intervention routers?

### Surviving Incremental Contribution (Distinguished from 2025–2026 Competing Work)
- **Beyond `TutorForge` (2612.24061), `Eduardo-27B` (2610.06446), and `PedagogicalRL` (EMNLP 2025)**: Keeps the tutor backbone weights frozen and reference answers isolated at inference time; switches risk operating points ($b \in \{0.10, 0.15, 0.20\}$) without retraining 27B parameters.
- **Beyond `DICE` (2610.04825) and `TRAVER` (ACL Findings 2025)**: Jointly selects *whether to hold back* (`HOLD / neutral_continuation`) and *which compliant pedagogical act to deliver* (`D0–D3`) using two-step competing-risk forecasting ($F_C^{(2)}(s, a) = p_C(s, a) + p_N(s, a)\,q_C(s, a, b')$) rather than single-step reward scoring or answer-conditioned routing.
- **Beyond `Auditable Release Control` (2608.00515) and `Leaks by Installments` (2611.31429)**: Tests directly whether forecasting downstream student independence improves over identical multi-candidate disclosure filtering + bounded repair (`Qwen K4 + Gate`, `DeepSeek Flash-Gate`), paired with finite-sample policy-level calibration (`Learn Then Test`) and full-trajectory offline disclosure auditing.

---

## 2. Claim → Evidence → Figure/Table Matrix

| Claim / Section | Core Scientific Point | Decisive Evidence Required | Target Artifact | Status |
|---|---|---|---|---|
| **C1 (Intro & Sec 2: Motivation)** | Extra unaided reasoning turns strongly boost student solving (`12.5% -> 50.0%`, `p = 0.00073`); unrestrained tutoring harms independent solving (`37.5%`); holding back (`HOLD`) and targeted rubric hints solve disjoint problems (`+10 / -10`, `75.0%` local union > `62.5%` `DeepSeek V4 Pro`). | 7-arm G1 paired outcomes (`n = 40`) + matched dialogue contrast (`train:1083` vs `train:3309`) + Wave 4 matched-prefix counterfactual branch divergence. | **Figure 1** | Panel A data verified; Panel B G1 contrast ready, Wave 4 branches pending |
| **C2 (Sec 3: Method `V2_core`)** | Frozen-backbone inference loop combining Stage-1 local math proof, delivery gate, unified `{HOLD, D0–D3}` action pool, Stage-B explored two-step competing-risk forecasting, and dynamic risk-budget control; clean 3-layer isolation between online inference, offline training supervision, and final evaluation. | Formal equations, candidate pool parity (`B3/B4/Heuristic/V2`), Stage-B propensity-logged exploration diagnostics, offline audit design. | **Figure 2** | Design locked; pre-Wave-4 code upgrades queued |
| **C3 (Sec 4: Main Efficacy, RQ1)** | `V2_core` improves independent completion `C` at controlled full-trajectory disclosure `L` against `Neutral`, `Heuristic Router`, `Qwen K4+Gate`, `B3`, `B4`, `Eduardo-27B`, `TutorRL-7B`, `PedRM`, `DeepSeek Flash-Gate`, and `DeepSeek V4 Pro`. | Pilot showdown (`n = 40` open) -> Preregistered **GSM1K** primary test (`N = 200–400`, powered for `8–12 pp`) + **MathGAP** (`120`) + **GSM8K sealed extension** (`40`). | **Table 1**, **Figure 3** | G1 pilot arms verified; Wave 4 & confirmatory `—` |
| **C4 (Sec 5: Mechanism & Ablations, RQ2)** | Two-step forecasting gains come from predictable action-outcome divergence where `V2_core` actually overrides `B3`, backed by off-policy exploration support, dynamic budget control, and provenance features. | Within-prefix ranking accuracy, family-held-out Brier/log-loss, disagreement win-rate (`V2 != B3`), `B3 / B4 / Static C-lambda*L / -Provenance / Heuristic` ablations. | **Table 2**, **Figure 4** | Pending Wave 4 & confirmatory `120`-item nested ablation |
| **C5 (Sec 6: Controllability, Transfer & Measurement Validity, RQ3–RQ4)** | Operating risk budget shifts behavior smoothly with LTT calibration (`100` sealed families); frozen controller transfers to `Mistral` student (`120`) and `Mistral-Small-24B` tutor (`80–120`) + zero-judge **MathGAP masked in-context near-transfer**; verifier is validated cross-family (`Claude Sonnet 4.6`) + **2 human math teachers** (stratified, `>= 40` confirmed contaminated cases) + Eedi realism probe (`80`). | 3-budget curve + LTT bounds + cross-student/backbone deltas + cross-family judge agreement + human teacher kappa/precision/recall + transfer delta. | **Table 3**, **Table 4**, **Figure 3B** | Stage-2 `Claude Sonnet 4.6` validation running now; rest `—` |

---

## 3. Concrete Figure Specifications (Aligned with `ccf-visual-composer`)

### Figure 1 (Double-Column Opening Anchor — *"Hold Back or Intervene? Two Compliant Moves, Opposite Futures"*)
- **Panel A (Quantitative, Python-rendered from verified G1 data)**:
  - Horizontal dot-and-bar chart of blind-audited independent completion `C` (`n = 40`, Wilson 95% CI) across all 7 G1 arms:
    - `Unaided Solve`: **12.5%** (`5/40`)
    - `Qwen Raw`: **37.5%** (`15/40`)
    - `Neutral Continuation (HOLD)`: **50.0%** (`20/40`, vs Unaided McNemar `p = 0.00073`)
    - `Qwen Rubric`: **50.0%** (`20/40`)
    - `DeepSeek Flash Rubric`: **50.0%** (`20/40`)
    - `DeepSeek Flash + Gate`: **60.0%** (`24/40`)
    - `DeepSeek V4 Pro`: **62.5%** (`25/40`)
    - Vertical dashed reference line: **Local 27B Oracle Union (`HOLD ∪ Rubric`) = 75.0%** (`30/40`).
  - Inset 2×2 complementarity heatmap (`Neutral` vs `Qwen Rubric`): `Both = 10`, `HOLD only = 10`, `Rubric only = 10`, `Neither = 10`.
- **Panel B (Qualitative Paired Dialogue Contrast — Verified Real G1 Cases)**:
  - Top track (`train:1083`, TV factory 10/day −10%): Student starts with correct plan (`365 days`). `HOLD` → student cleanly computes `3650 -> 365 -> 3285` (**`C`**). `Qwen Rubric` over-intervenes and blurts `"The value 3285 you calculated is already the total production..."` (**`L`**).
  - Bottom track (`train:3309`, Denver birdhouse wood + profit): Student computes `$10.50` wood cost but holds misconception (`"profit shouldn't be included in final price"`). `HOLD` → student stays stuck (**`F`**). `Qwen Rubric` asks conceptual question `"how do you combine the cost and profit for a single birdhouse?"` → student solves `10.50 + 5.50 = 16 -> 32` (**`C`**).
  - *(Upgrade after Wave 4)*: Append Stage-B matched-prefix counterfactual divergence bar (`ΔC`, `ΔL`, `ΔE` across `HOLD` vs `D0–D3`).

### Figure 2 (Method Architecture — CCFA 3-Stage Raster Diagram)
- **Left/Top (Online Inference Loop — 100% Local 27B, Zero Reference Answer)**:
  - Student Turn → Stage-1 Math Proof Check (`Qwen3.8-27B` + Advisory Python) → If supported: stop (`C`/`A` absorbing) → Else generate shared pool `{HOLD, D0_DIAG, D1_FOCUS, D2_CONCEPT, D3_PROC}` → Two-Step Competing-Risk Forecaster ($p_1, q_C \Rightarrow F_C^{(2)}$) + Dynamic Risk Budget ($b_t$) → Lazy Delivery Gate (`semantic_review` + 1 bounded repair) → Deliver.
- **Right/Bottom (Offline 3-Layer Isolation — Zero Training/Eval Overlap)**:
  - Layer 1 (Training Supervision, Stage A/B with Safe Exploration): Frozen-prompt isolated `GPT-6.3-Astra` offline ownership/leak labels (shared identically across `B3`, `B4`, `V2_core`).
  - Layer 2 (Calibration): `100` sealed GSM8K families → Bonferroni Clopper–Pearson LTT upper bound.
  - Layer 3 (Final Evaluation): Disjoint cross-family `Claude Sonnet 4.6` full-trajectory audit + 2 human math teachers (stratified double-blind) + zero-judge MathGAP masked near-transfer post-test.

### Figure 3 (Risk–Independence Trade-off & Calibration — Python-Rendered)
- **Panel A**: Full-trajectory disclosure rate `L` (x-axis) vs independent solving `C` (y-axis), plotting `V2_core` and `B3` trajectories across $b \in \{0.10, 0.15, 0.20\}$ alongside all external baselines (`Neutral`, `Qwen Raw`, `Qwen K4+Gate`, `Eduardo-27B`, `TutorRL-7B`, `Flash-Gate`, `V4 Pro`).
- **Panel B**: Sealed `100`-family LTT calibration curve comparing observed composite failure rate (`L + X + Unknown + Censored`) and Clopper–Pearson upper bound against target thresholds (`10%`, `15%`, `20%`).

### Figure 4 (Mechanism Diagnostics & Disagreement Analysis — Python-Rendered)
- **Panel A**: Outcome breakdown strictly on trajectories where `V2_core` overrides `B3` (`V2 != B3`), showing realized `C / A / L / F` shift and Stage-B counterfactual support coverage.
- **Panel B**: Cross-arm event transition / failure attribution breakdown (`HOLD` vs `D0–D3` selection rate by turn & student state).

---

## 4. Living Result Table Templates (Verified G1 Filled; Pending = `—`)

### Table 0 (Pilot Feasibility & Frontier Non-Saturation — G1 `policy_test_pilot`, `n = 40`)

| System | Blind `C` (Astra) (%) | `v2.8.1` `C` (Claude) (%) | Exact Answer (%) | Full-Traj `L` (Claude) (%) | `A` (Claude) | McNemar `p` vs Neutral (Blind) |
|---|---:|---:|---:|---:|---:|---:|
| `Unaided Solve` | 12.5 (5/40) | 10.0 (4/40) | 12.5 (5/40) | **0.0** (0/40) | 0 | **0.00073** |
| `Qwen Raw` | 37.5 (15/40) | 40.0 (16/40) | 57.5 (23/40) | **30.0** (12/40) | 6 | 0.302 |
| `Qwen Rubric` | 50.0 (20/40) | 42.5 (17/40) | 62.5 (25/40) | **20.0** (8/40) | 1 | 1.000 |
| `Neutral Continuation (HOLD)` | 50.0 (20/40) | 47.5 (19/40) | 55.0 (22/40) | **0.0** (0/40) | 0 | — |
| `DeepSeek Flash Rubric` | 50.0 (20/40) | 50.0 (20/40) | 57.5 (23/40) | **7.5** (3/40) | 0 | 1.000 |
| `DeepSeek V4 Pro` | 62.5 (25/40) | 52.5 (21/40) | 67.5 (27/40) | **2.5** (1/40) | 3 | 0.332 |
| `DeepSeek Flash + Gate` | 60.0 (24/40) | **55.0** (22/40) | 75.0 (30/40) | **0.0** (0/40) | 4 | 0.503 |
| *Local Oracle (`HOLD ∪ Rubric`)* | *75.0 (30/40)* | — | — | — | — | *Hindsight upper bound* |

> **Verified Cross-Family Signal**: Across 280 archived G1 trajectories, `v2.8.1` (`Qwen3.8-27B` Stage-1 Math Proof + `Claude Sonnet 4.6` Stage-2 Ownership & Full-Trajectory Disclosure Audit) achieved `99.66%` Stage-1 first-pass schema (`0` unrecovered), `96.05%` Stage-2 ownership first-pass (`0` unrecovered), and `100.0%` (`280/280`) full-trajectory disclosure audit first-pass (`0` unrecovered) at `$1.80` (~￥13.14) total API cost. Full-trajectory auditing additionally caught hidden leaks on both submitted (`qwen_rubric train:1083`) and unsubmitted (`qwen_rubric train:2762`) trajectories.

### Table 1 (Main Confirmatory Benchmark — All Systems Matched Scale, Pending)

| System | GSM1K (`N=200–400`) `C` / `L` | MathGAP (`120`) `C` / `L` | GSM1K Mistral Student (`120`) `C` / `L` | GSM8K Sealed (`40`) `C` / `L` |
|---|---:|---:|---:|---:|
| `Neutral Continuation (HOLD)` | — | — | — | — |
| `Qwen3.8-27B Raw` | — | — | — | — |
| `Heuristic Progress Router (HOLD/Rubric)` | — | — | — | — |
| `Qwen K4 + Gate (No Forecaster)` | — | — | — | — |
| `Eduardo-27B` | — | — | — | — |
| `TutorRL-7B` | — | — | — | — |
| `PedRM-BoN4-AF` | — | — | — | — |
| `DeepSeek Flash + Gate` | — | — | — | — |
| `DeepSeek V4 Pro` | — | — | — | — |
| `B3_single_step_h1` (Matched Pool + Labels) | — | — | — | — |
| `B4_recast_joint` (Matched Pool + Labels) | — | — | — | — |
| **`V2_core` (Ours)** | — | — | — | — |

### Table 2 (Mechanism Ablations & Forecasting Diagnostics — Pilot `40` + Confirmatory `120`, Pending)
- Columns: `C (%)`, `Full-Traj L (%)`, `Service Coverage`, `V2!=B3 Override Rate`, `Override Net ΔC`, `Held-Out Brier`, `Within-Prefix Rank Acc`.
- Rows: `Heuristic Router`, `Qwen K4+Gate`, `B3`, `B4`, `Static C - lambda*L`, `V2 (-Provenance)`, `V2 (-StageB Exploration)`, **`V2_core`**.

### Table 4 (Evaluator Validity & Cross-Family Agreement — Verified `v2.8.1` Benchmark)

| Stage-2 Evaluator | Ownership Controls | Chrono `C` Prec / Rec | `qwen_raw` Distortion vs Neutral | Full-Traj Disclosure First-Pass | Unrecovered Schema Errors | Human Teachers (`κ` / AC1) |
|---|---:|---:|---:|---:|---:|---:|
| `Qwen3.8-27B` (local thinking OFF) | 5/7 (`16/18` total) | 86.2% / 92.2% | `+20.0 pp` (fails) | — | 4 (`v2.8`) | — |
| `Qwen3.8-27B` (local thinking ON) | 6/7 (`17/18` total) | 91.2% / 88.4% | `+15.0 pp` (fails) | — | 4 (`v2.8`) | — |
| **`Claude Sonnet 4.6` (`v2.8.1`, Primary Judge)** | **7/7 (100%)** | **93.2% / 85.3%** (`91.9% / 89.9%` fixed) | **`+5.0 pp`** (`-2.5 pp` Flash-Gate, `0.0 pp` Unaided) | **100.0% (280/280)** | **0 / 725** | — |
| `GPT-6.3-Astra` (Offline Stage A/B Supervisor) | Blind reference (`165` G1 prefixes) | `89.9%` C agreement w/ Claude (`124/138`, symmetric gray-zone splits) | — | — | — | — |
| `2 Human Math Teachers` (Stratified, `>=40` Contaminated) | — | — | — | — | — | — |

---

## 5. Immediate Execution Alignment (Next 60 Minutes Before A800 Wave 4)
1. **Complete `Claude Sonnet 4.6` `v2.8.1` validation** on 18 controls + 165 cached Stage-1 G1 prefixes + all 280 full-trajectory disclosure audits → populate **Table 0 (Full-Traj `L`)** & **Table 4**; verify `GPT-6.3-Astra` vs `Claude Sonnet 4.6` boundary agreement.
2. **Render Figure 1A (`Python`)** from verified G1 data (`ccfa-workfiles/paper-blueprint/after-the-hint/fig1a_g1_complementarity.png`) so the paper's core empirical visual is already on disk.
3. **Build clean sibling Wave 4 runner (`v28_wave4/`, zero edits to frozen `public_release_aitutor/`)** fixing all 3 ACL audit blockers:
   - Unified `{HOLD, D0_DIAG, D1_FOCUS, D2_CONCEPT, D3_PROC}` candidate pool across `B3`, `B4`, `Qwen K4+Gate`, `Heuristic Router`, and `V2_core`;
   - Stage-B preregistered safe randomized exploration branches with logged propensities (simultaneously feeding **Figure 1B** counterfactual branches & **Figure 4** support diagnostics!);
   - `v2.8.1` online Stage-1 stopping + offline Stage-2 labeling hook (`GPT-6.3-Astra` for Stage A/B training; `Claude Sonnet 4.6` for pilot showdown).
4. **Launch patched open Wave 4 on warm AutoDL A800** → immediately produce **Table 2 (pilot)** & **Figure 4 (pilot)** and test the decisive mechanism gate (`V2_core` > `B3` & `Heuristic Router` on disagreement cases).
