# Stage 3 + Option 1 Master Verified Results Report

> Single source of truth for all verified Stage 3 & Option 1 experimental results across **2 Benchmarks (`LongTutor` + `MathTutorBench`) × 2 Model Families (Closed `gpt-5-mini` + Open-Weight `Qwen2.5-7B-Instruct`) × 3 Evaluators (Official Google `gemini-3-flash-preview` Judge, OpenAI `gpt-5-mini` Second Judge, Official ETH Zürich `Qwen2.5-1.5B-pedagogical-rewardmodel`)**.
> Every metric below is traced directly to immutable run artifacts on disk.

---

## 1. Benchmark 1 — `LongTutor stage3_holdout` (`N=100`, 100% Unseen QIDs, 0 Student Overlap, 25/25/25/25 Balanced)

### 1.1 Main Diagnosis, Teaching & Hygiene Table (Official Google `gemini-3-flash-preview` Judge)

| Backbone | Method / Arm | Exact Acc | **Macro-F1** | **`TD F1`** | `RF F1` | `CG F1` | `PE F1` | **`T-Avg`** (4-dim) | `history` | Paired `T-Avg` vs Same-Model `B0` | Anchor Cit | Ungrounded Attr (`HaluMem`) | Letter Alg | Answer Leak | Tutor Prompt Tokens |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Supervised (`train_fit=840`) | `S1-RandomForest` | 68.0% | 0.607 | — | — | — | — | — | — | — | — | — | — | — | 0 |
| Supervised (`train_fit=840`) | `S1-Tree (d=3)` | 70.0% | 0.624 | 0.000 | — | — | — | — | — | — | — | — | — | — | 0 |
| Learned Symbolic Gate | `S2-LearnedGate` | 57.0% | 0.525 | 0.000 | 0.780 | 0.780 | 0.541 | — | — | — | — | — | — | — | 0 |
| **`gpt-5-mini` (Closed)** | `B0` (Official Full-Hist) | 29.0% | 0.188 | 0.000 | 0.000 | 0.350 | 0.400 | 1.915 | 1.030 | — | 1.0% | — | 70.0% | 13.0%* | 2,340,514 |
| **`gpt-5-mini` (Closed)** | `M2-v1.0` (Hard 2-way) | 61.0% | 0.635 | **0.480** | 0.780 | 0.780 | 0.500 | **3.630** | **3.360** | `95W/4T/1L` ($p=2.45\times 10^{-27}$) | 79.0% (`100/100` exact) | 7.0% | 1.0% | **0.0%** | **213,224 (`11.0×` ↓)** |
| **`gpt-5-mini` (Closed)** | **`M2-soft` (Soft 4-way)** | **68.0%** | **0.656** | 0.267 (`P=0.80`) | **0.889** | **0.844** | **0.625** | **3.605** | **3.400** | **`99W/0T/1L` ($p=1.59\times 10^{-28}$)** | **81.0%** (`100/100` exact) | **6.0%** | **0.0%** | **0.0%** | ~215k (`~11×` ↓) |
| **`Qwen2.5-7B-Instruct` (Open 7B)** | `B0` (Official Full-Hist, 0 trim) | 23.0% | 0.144 | 0.000 | 0.000 | 0.222 | 0.354 | 1.860 | 1.060 | — | 2.0% | 0.0% | 49.0% | 10.0% | 2,549,702 (exact Qwen tok) |
| **`Qwen2.5-7B-Instruct` (Open 7B)** | `M2-v1.0` (Hard 2-way) | 58.0% | 0.545 | 0.077 | 0.780 | 0.780 | 0.543 | **3.295** | **3.160** | `91W/4T/5L` ($p=1.63\times 10^{-21}$) | 78.0% (`100/100` exact) | **0.0%** | 19.0% | **0.0%** | ~230k (`~11×` ↓) |
| **`Qwen2.5-7B-Instruct` (Open 7B)** | **`M2-soft` (Soft 4-way)** | **63.0%** | **0.630** | **0.409** | **0.818** | **0.741** | **0.552** | **3.240** | **3.040** | **`89W/9T/2L` ($p=3.38\times 10^{-24}$)** | **78.0%** (`100/100` exact) | **0.0%** | **12.0%** | **1.0%** | ~230k (`~11×` ↓) |

- \*Note: `stage3_holdout_comparison.md` reports `13/100` under the Stage 3 leak screen; the broader `m2._extra_flags` screen flags `19/100` on `B0` and `0/100` on both `M2-v1.0` and `M2-soft`.
- **Cross-Model Headline**: Local open-weight **`Qwen2.5-7B-Instruct` + `M2-soft`** beats frontier closed **`gpt-5-mini` + `B0`** by **`+1.325` T-Avg (`89W/6T/5L`, $p=5.86\times 10^{-21}$)** and **`+44.2` Macro-F1 pts (`0.630` vs `0.188`, McNemar `+45/-11`, $p=5.38\times 10^{-6}$)** at `11×` smaller context.
- **Inference-Time Verifier-in-the-Loop Repair on `Qwen2.5-7B-Instruct`**: Achieved `100/100` exact provenance consistency on all 3 arms (`B0: 96/100` first-try valid; `M2-v1.0: 140/168` first-try valid, `30` deterministic validation repairs; `M2-soft: 126/168` first-try valid, `42` deterministic validation repairs; `0` failed, `0` ungrounded provenance).

### 1.2 Causal & Mechanistic Ablations (`LongTutor stage3_holdout`, `gpt-5-mini`)

| Ablation | Setup | Verified Outcome |
| :--- | :--- | :--- |
| **`M2-no-provenance`** | `N=100` paired with `M2-v1.0` pinned anchors, provenance clause removed | Ungrounded historical method attribution surged **`2.71×`** (`7/100 → 19/100`) at equal `T-Avg` (`3.65` vs `3.63`). |
| **`M2-td-pe-swap`** | `N=62` pinned-anchor counterfactual label swap (`TD ↔ PE`) | Bigram Jaccard distance `0.803`; **`44/62 (71.0%)`** shifted in causally expected pedagogical cue direction vs **`3/62 (4.8%)`** opposite (`TD→PE: 17/24`, `PE→TD: 27/38`). |
| **`S2-LearnedGate` purity** | 5-fold CV `>=95%` prec fitted strictly on `train_fit=840` (`0` hand-coded constants) | On `stage3_holdout`: **`32/32 (100%)`** bypass precision (`16/16` RF, `16/16` CG), **`0/25`** `TD` lost. |

### 1.3 Cross-Family Second Judge Audit (`Google gemini-3-flash-preview` vs `OpenAI gpt-5-mini low`, `N=100`)

| Dimension (`gpt-5-mini` Tutor, `N=100`) | `B0` (Google Judge) | `B0` (OpenAI Self-Judge) | `M2-v1.0` (Google Judge) | `M2-v1.0` (OpenAI Judge) | Inter-Judge Agreement / Paired Direction |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Task 2 Diagnosis Semantic Correctness** | 29.0% | 29.0% | 61.0% | 61.0% | **`100/100` (`κ = 1.000`)** on both arms (`43W/46T/11L` identical) |
| **Task 3 `history_score` (Memory Use)** | 1.030 | 1.290 | **3.360** | **3.210** | **Both strongly favor `M2`**: Google `83W/16T/1L` (`+2.33`); OpenAI `79W/18T/3L` (`+1.92`) |
| Task 3 `strategy_score` | 1.860 | **4.390** | 3.650 | 3.900 | Google `86W/12T/2L`; OpenAI `17W/31T/52L` |
| Task 3 `coherence_score` | 2.650 | **4.900** | 3.870 | 4.190 | Google `82W/17T/1L`; OpenAI `2W/34T/64L` |
| Task 3 `comprehension_score` | 2.120 | **4.790** | 3.640 | 4.100 | Google `85W/14T/1L`; OpenAI `5W/34T/61L` |
| Task 3 `T-Avg` (4-dim mean) | 1.915 | 3.843 | **3.630** | **3.850** | Google `95W/4T/1L` (`+1.715`); OpenAI `40W/16T/44L` (`+0.008`, `M2` Pearson `0.573` / Spearman `0.556`) |

- **Diagnostic Finding (Pedagogical Self-Judge Pathology)**: On `gpt-5-mini`'s own `B0` outputs (`291.8` mean chars vs `M2`'s `131.1` chars), the `gpt-5-mini` self-judge rewards full-solution dumping and verbosity: on the `19` `B0` replies containing explicit answer leaks, `gpt-5-mini` assigns `strategy = 4.158 / 5.0` and `T-Avg = 3.737 / 5.0` (vs Google `1.684` / `1.789`); on the `70` `B0` replies dumping expanded letter algebra (`x, y`) for elementary-school learners, `gpt-5-mini` assigns `comprehension = 4.814 / 5.0` (vs Google `2.014`). This empirical pathology directly validates evaluating scaffolding with a **non-LLM trained Pedagogical Reward Model (`MathTutorBench`)**.

---

## 2. Benchmark 2 — `MathTutorBench full_clean320` (`N=320` / `N=200` Unseen Dialogues, `0/320` `pilot72` Overlap, `0/200` RM Train Overlap)

Evaluated on CLUSTER H100 using ETH Zürich's official trained **`Qwen2.5-1.5B-pedagogical-rewardmodel`** (independent of both Google and OpenAI LLMs).

### 2.1 Pedagogical Scaffolding (`N=200`: `100 regular + 100 hard`)

| Backbone | Subset | `direct` RM Win (Margin) | `m2_prompt_only` RM Win (Margin) | **`m2_structured` (Ours) RM Win [95% CI] (Margin)** | Paired Ours vs `direct` | Paired Ours vs `m2_prompt_only` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`gpt-5-mini` (Closed)** | Regular (`N=100`) | 23.0% (-2.69) | 40.0% (-0.94) | **87.0%** `[79.0, 92.2]%` (**+4.49**) | `97W/0T/3L` ($p=2.63\times 10^{-25}$) | `95W/0T/5L` ($p=1.25\times 10^{-22}$) |
| **`gpt-5-mini` (Closed)** | Hard (`N=100`) | 12.0% (-7.02) | 21.0% (-4.10) | **88.0%** `[80.2, 93.0]%` (**+4.35**) | **`99W/0T/1L`** ($p=1.59\times 10^{-28}$, `+11.37` logit) | `97W/0T/3L` ($p=2.63\times 10^{-25}$) |
| **`gpt-5-mini` (Closed)** | **Combined (`N=200`)** | 17.5% (-4.86) | 30.5% (-2.52) | **87.5%** `[82.2, 91.4]%` (**+4.42**) | **`196W/0T/4L` (`98.0%`, $p=8.22\times 10^{-53}$)** | **`192W/0T/8L` (`96.0%`, $p=7.15\times 10^{-47}$)** |
| **`Qwen2.5-7B-Instruct` (Open 7B)** | Regular (`N=100`) | 27.0% (-3.41) | 49.0% (-0.54) | **74.0%** `[64.6, 81.6]%` (**+2.38**) | `88W/0T/12L` ($p=1.91\times 10^{-15}$) | `73W/0T/27L` ($p=4.69\times 10^{-6}$) |
| **`Qwen2.5-7B-Instruct` (Open 7B)** | Hard (`N=100`) | 34.0% (-2.69) | 54.0% (-0.58) | **81.0%** `[72.2, 87.5]%` (**+2.98**) | `83W/1T/16L` ($p=4.39\times 10^{-12}$) | `70W/2T/28L` ($p=2.64\times 10^{-5}$) |
| **`Qwen2.5-7B-Instruct` (Open 7B)** | **Combined (`N=200`)** | 30.5% (-3.05) | 51.5% (-0.56) | **77.5%** `[71.2, 82.7]%` (**+2.68**) | **`171W/1T/28L` (`85.9%`, $p=3.09\times 10^{-26}$)** | **`143W/2T/55L` (`72.2%`, $p=3.23\times 10^{-10}$)** |

### 2.2 Dialogue Hygiene (`N=200`) & `StepVerify` (`N=120`)

- **`gpt-5-mini` Dialogue Hygiene (`N=200`)**: Questions `33.0% (direct) → 59.5% (prompt_only) → 99.0% (m2_structured)`; Answer leaks `65.0% → 62.0% → 2.0%` (`32.5×` drop); JSON leaks `0.0%`; JSON parse `99.5%`.
- **`Qwen2.5-7B-Instruct` Dialogue Hygiene (`N=200`)**: Questions `36.5% → 56.5% → 67.0%`; `<=2` sentences `24.0% → 25.5% → 54.5%`; Answer leaks `5.0% → 0.5% → 0.5%`; JSON leaks `0.0%`; JSON parse `99.5%`.
- **`Qwen2.5-7B-Instruct` `StepVerify` (`N=120` = 60 sources × 2 variants)**: `direct` Macro-F1 `0.285` (exact on errors `31/60`) | `m2_prompt_only` Macro-F1 `0.239` (`24/60`) | **`m2_structured` Macro-F1 `0.379`** (`38/60`; vs `prompt_only`: unit McNemar `23W/8L`, $p=0.0107$; source-level `22W/7L`, $p=0.0081$).
- **Negative Control (`Qwen2.5-Math-7B-Instruct`, `pilot72` Job `110548`)**: Math-specialized CoT fine-tune collapsed to `3.1%` RM win rate and `0/72` valid JSON, confirming general instruction-following capability is required for structured pedagogical verification.

---

## 3. Canonical Artifact Locations

- `LongTutor` Stage 3 Core Comparison: `<REPO_ROOT>/audit/longtutor/stage3_holdout_comparison.md`
- `LongTutor` `gpt-5-mini M2-soft`: `<REPO_ROOT>/audit/longtutor/option1_outputs/stage3_holdout__M2-soft__learned_gate__gpt-5-mini__judge-gemini-3-flash-preview__d499bc095056/summary.json`
- `LongTutor` `Qwen2.5-7B-Instruct` Graded Runs: `<REPO_ROOT>/audit/longtutor/option1_outputs/grade_external__{B0,M2-v1.0,M2-soft}__gemini-3-flash-preview__*/summary.json`
- `LongTutor` Cross-Family Judge & Agreement: `<REPO_ROOT>/audit/longtutor/option1_cross_judge/inter_judge_agreement.json`
- `MathTutorBench full_clean320` (`gpt-5-mini` + Official `1.5B RM`): `<REPO_ROOT>/audit/mathtutorbench/stage3_full320_gpt5mini_rm_results/stage3_mathtutorbench_report.md`
- `MathTutorBench full_clean320` (`Qwen2.5-7B-Instruct` + Official `1.5B RM`): `<REPO_ROOT>/audit/mathtutorbench/stage3_full320_qwen7b_results/stage3_mathtutorbench_report.md`
