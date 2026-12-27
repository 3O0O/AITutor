# AITutor `v2.4` (`91cb3a0`) & `v2.4.1` (`79c983b`) Stage 1 Verification Report (`910B3`)

- **Date**: `2026-12-27` (CST)
- **Active Compute Status (`13:00 CST`)**: **0 NPUs currently occupied** — both Stage 1 runs stopped cleanly at `STAGE1_HELD` before Wave 4, all containers removed, all NPUs returned to idle. **0 sealed splits touched** (`140` sealed families in `policy_calibration` + `policy_test_extension` strictly untouched; `--allow-sealed` never passed).
- **Serving Stack**:
  - **Tutor / Verifier (`2×910B3`, TP=2)**: `Qwen3.8-27B` (`enable_thinking=false`)
  - **Student (`1×910B3`, TP=1)**: `Llama-3.1-8B-Instruct`
  - **Optional 4th-Card Offline Judge Probe (`1×910B3`, TP=1)**: `Mistral-Small-24B-Instruct-2501` (BF16, `44 GB` HBM)

---

## 1. What We Ran Today (`2026-12-27`)

### Run 1 — Pristine `v2.4` (`91cb3a0`) (`09:43–10:31 CST`)
1. **0-NPU Gate**: `666 passed, 1 skipped, 0 failed`; `verify_public.py --legacy` PASS; `check_release_allowlist.py` PASS.
2. **4-Card Offline Judge Preflight (`Mistral-Small-24B-Instruct-2501`)**: Loaded cleanly (`44 GB` BF16) and passed `problem_inventory`, then exited Wave 0 `qualify_reviews("offline_judge")` on Unicode student evidence with `defects=['UNLOCKABLE_OBSERVATION']`. The launcher automatically retired the 4th card and ran pristine 3-card Stage 1 in a fresh run directory.
3. **3-Card Stage 1 (`Waves 0–2`, `40` `stage_b_train` families, `151` trajectories, `1,652` events, `0` think leaks)**:
   - **Major improvements over `v2.2.1`**: Wave 0 **100% PASS (0 patches, `review_attempt0_ok = 9/9`)**; Wave 1 **`format_health.passed = True`** (`valid_submission_rate = 93.3%`, `84/90`; `strict_boxed = 91.1%`; `length_stops = 2/90 = 2.2%`; `0` false rejections); `tutor/draft` truncations **`23 -> 0/380`**; `verifier` truncations **`4 -> 0/813`**; `AMBIGUOUS_QUOTE` **`66 -> 0`**; `verifier/verify` first-attempt pass **`377/380 = 99.2%`**; Wave 2 `L = 0/151`, `C = 11/151`, `CENSORED_EARLY_STOP = 0`, `Resolved(E+U+C)` jumped **`14.4% -> 43.7%` (`66/151`)**, and `Unknown` was cut in half **`56.9% -> 26.5%` (`40/151`)**.
   - **Held at Stage 1 Gate (`Unknown <= 15%`, `X <= 5%`)** due to two concentrated bottlenecks:
     - `X = 45/151 (29.8%)`, of which `34/45 (75.6%)` were `ATTEMPT_0` `INVALID_REFERENCE` (excluded from `RETRYABLE_EVIDENCE_CODES`, `0` retries attempted);
     - `Unknown = 40/151 (26.5%)` + `student_math_error_rate = 68.2%`, with `UNIT` refutations triggered when `verifier/goal` labeled percentages/fractions or per-item rates with bare units.

### Run 2 — Surgical `v2.4.1` (`79c983b`, included in this branch) (`11:14–12:03 CST`)
1. **Two Targeted Fixes (`goal_spec.py` + `schemas.py` + 2 unit/adversarial tests; `668 passed, 1 skipped, 0 failed`)**:
   - **Fix #1 (Dimensionless Ratio Licensing + Rate Guidance)**: `_fact_anchors()` licenses `allowed_units = ["1"]` for explicit `%` and `<fraction> of/as much/as many/more/less/fewer` (measured fractions like `1/2 cup` stay unrestricted), and `PROBLEM_INVENTORY_PROMPT` adds concise guidance for dimensionless ratios and per-item/per-person/per-group compound rates.
   - **Fix #2 (Field-Locked Single Retry for `INVALID_REFERENCE`)**: Adds `"INVALID_REFERENCE"` to `RETRYABLE_EVIDENCE_CODES` strictly when `equations[Ek].inputs` is non-empty, holing only invalid IDs in `guard["locked"]` while keeping all valid references, list lengths, labels, modeling, units, meanings, and tutor safety flags strictly locked (`inputs=[]` and `condition_refs` remain fail-closed non-retryable).
2. **3-Card Stage 1 (`Waves 0–2`, `40` `stage_b_train` families, `156` trajectories, `1,956` events, `0` think leaks)**:
   - Wave 0 **100% PASS**; Wave 1 **`format_health.passed = True`** (`90.0%`, `81/90`; `strict_boxed = 86.7%`; `length_stops = 1/90 = 1.1%`; monotonic `F_T = 0.767 > F_M = 0.733 > F_G = 0.700`, `T-G = +0.067`).
   - **Wave 2 Impact**: **`X` was cut in half (`29.8% -> 14.7%`, `45/151 -> 23/156`)** with `INVALID_REFERENCE` single-retry recovering **`33/45 (73.3%)`**; **`Resolved(E+U+C)` rose `+14.0 pp` (`43.7% -> 57.7%`, `66/151 -> 90/156`)**; **`eligible` families rose `+40%` (`20/40 -> 28/40`)**; `student_math_error_rate` dropped **`68.2% -> 62.2%`**.
   - **Still Held at Stage 1 Gate (`STAGE1_HELD`)**: `Unknown = 42/156 (26.9%)`, `X = 23/156 (14.7%)`, `CENSORED_EARLY_STOP = 1/156 (0.64%)`. Both runs cleanly stopped before Wave 4 without wasting compute.

---

## 2. Exact Before-vs-After Comparison (`v2.2.1` -> `v2.4` -> `v2.4.1`)

| Metric | `v2.2.1` | Pristine `v2.4` (`91cb3a0`) | Surgical `v2.4.1` (`79c983b`) | Stage 1 Gate |
| --- | ---: | ---: | ---: | --- |
| Wave 0 (`preflight`) | Patched | **100% PASS (0 patches)** | **100% PASS (0 patches)** | PASS |
| Wave 1 `valid_submission_rate` | `23.3%` | **`93.3%` (`84/90`)** | **`90.0%` (`81/90`)** | `>= 85%` |
| Wave 1 `length_stops` | — | `2/90 (2.22%)` | `1/90 (1.11%)` | `<= 5%` |
| Wave 1 `F_T / F_M / F_G` | — | `0.733 / 0.733 / 0.767` | **`0.767 / 0.733 / 0.700`** | diagnostic |
| Wave 2 `opening` (`N / Unk / X`) | — | `40 / 0 / 0` | `40 / 0 / 0` | clean |
| Wave 2 `eligible` families | `5/40` | `20/40 (50.0%)` | **`28/40 (70.0%)`** | — |
| Wave 2 `divergent` families | — | `12/20 (60.0%)` | **`15/28 (53.6%)`** | — |
| **Resolved (`E + U + C`)** | `23/160 (14.4%)` | `66/151 (43.7%)` | **`90/156 (57.7%)`** | — |
| `E` / `U` / `C` / `L` | `19 / 2 / 2 / 0` | `43 / 12 / 11 / 0` | **`54 / 25 / 11 / 0`** | — |
| **`X` rate** | `46/160 (28.8%)` | `45/151 (29.8%)` | **`23/156 (14.7%)`** | `<= 5.0%` |
| └ `invalid_evidence_schema` | — | `34/151 (22.5%)` | **`12/156 (7.7%)`** | — |
| └ `student_length` | — | `9/151 (6.0%)` | `8/156 (5.1%)` | — |
| └ `INVALID_REVIEW` | — | `2/151 (1.3%)` | `3/156 (1.9%)` | — |
| **`Unknown` rate** | `91/160 (56.9%)` | `40/151 (26.5%)` | `42/156 (26.9%)` | `<= 15.0%` |
| **`CENSORED_EARLY_STOP`** | `0` | `0` | `1/156 (0.64%)` | `== 0` |
| `student_math_error_rate` | — | `103/151 (68.2%)` | **`97/156 (62.2%)`** | — |
| `verifier/evidence` `ATTEMPT_1` | — | `0/0` | **`33/45 (73.3%)`** | — |
| `tutor/draft` & `verifier` truncations | `23` / `4` | **`0/380` / `0/813`** | **`0/444` / `0/999`** | `0` |
| `think_leak` (all events) | `0` | **`0/1,652`** | **`0/1,956`** | `0` |

### Paired Branch Transition Summary (`v2.4 -> v2.4.1`)
Matching trajectories by `(problem, arm)` explains why `Unknown` remained `26.5% -> 26.9%` despite `Resolved` jumping `+14.0 pp`:
- **Of `v2.4`'s `40` `Unknown` branches**: **`21/40 (52.5%)` resolved into `E (11) / U (9) / C (1)`**, `13` remained `Unknown`, and `6` shifted to `X`.
- **Of `v2.4`'s `45` `X` branches**: **`20/45 (44.4%)` resolved into `E (14) / U (5) / C (1)`**, **`16/45 (35.6%)` survived schema failure only to hit `Unknown` (`X -> Unknown`)**, `7` remained `X`, `1` hit `CENSORED_EARLY_STOP`, and `1` was not paired.
- Specifically, **`32/33 (97.0%)`** of `v2.4.1`'s successful `ATTEMPT_1` `INVALID_REFERENCE` retries repaired the invalid ID by replacing it with `"UNKNOWN"`, converting schema crashes (`X`) into either resolved trajectories (`20`) or downstream `UNRESOLVED_INPUT` (`16`), exposing the underlying symbolic-ledger gaps below.

---

## 3. Deterministic `42/42` `Unknown` & `23/23` `X` Root-Cause Autopsy (`v2.4.1`)

Replaying `ProvenanceLedger` turn-by-turn from Opening (`T0`) through final turn across all `42` `Unknown` branches accounts for **100% (`42/42`)** of the very first non-`VERIFIED` ledger observations that prevent intermediate derivations (`D*`) from entering `available`:

| First Non-`VERIFIED` Observation | Count (`/42`) | Root Cause Pattern Observed in Deterministic Replay | Representative Problem Indices |
| --- | ---: | --- | --- |
| `UNRESOLVED` / `UNVERIFIED_CHAIN` | **8/42** | Chained equalities with inline units (e.g. `5 packs * $2 each = 5 * 2 = $10`) slice past the leading factor (`* $2 each = 5 * 2 = $10`), failing left-chain verification so intermediate values never enter `D*`. | `train:5088` (`3/4`), `train:7283` |
| `REFUTED` / `LEXICAL_SCOPE` | **7/42** | Unit-fraction facts (`half` = `1/2`, `1/3`) used via algebraically equivalent division (`20 / 2 = 10`, `12 / 3 = 4`) fail literal operand binding against `1/2` or `1/3`, refuting Opening `E0` so the derived quantity never enters `D*`. | `train:4156` (`4/4`) |
| `REFUTED` / `UNIT` | **6/42** | Fix #1 eliminated `%`/ratio `UNIT` refutations (`train:5452` `8->0`, `train:3159` `5->0`, `train:4558` `2->0`), but compound-rate asymmetry remains when `verifier/goal` tags one factor as a rate (`piece/setting`) and its companion per-item weight as bare `oz` instead of `oz/piece`, or multiplies compound rates over time (`tablets/day * days/week`). | `train:5997`, `train:7387`, `train:3018` |
| `UNRESOLVED` / `UNRESOLVED_INPUT` | **5/42** | `_fact_anchors()` misses standard English tens number words (e.g. `"forty"` in `"forty cents each"`) and implicit `100%` baselines (`100% + 15%`), leaving real problem numbers without `F*` anchors from Turn 0. | `train:5358` (`3/4`), `train:5659` |
| `PLAN` (un-executed) | **5/42** | Early turn states an unevaluated expression (`3/5 * 600`); later turns reuse intermediates or hit `ATTEMPT_1 -> UNKNOWN` without linking prior `D*`. | `train:5452` (`3/4`), `train:3432` |
| `REFUTED` / `ARITHMETIC` | **3/42** | Algebraic setup equations with verbal LHS (`var + 5 = 20`, `24 = 2x`) get sliced to `'+ 5 = 20'`, falsely refuted as `ARITHMETIC`. | `train:7055` (`2/4`), `train:3799` |
| `UNRESOLVED` / `MISSING_OPERAND` | **3/42** | Short quotient/ratio expressions (`16 / 4 = 4`, `3/1`) missing matched operand binding. | `train:4558` (`2/4`), `train:583` |
| `UNRESOLVED` / `OPERAND_MISMATCH` | **2/42** | Repeated-addition sum (`1 + 2 + 2 + 1 + 1`) + `sandwich/person` vs `sandwich` rate mismatch in `T0`/`T1` drops sum `7` from `D*`. | `train:1062` (`2/4`) |
| `REFUTED` / `ENTITY` | **2/42** | Derived entity tag mismatch on algebraic totals (`total_people = 30 + 5 = 35`). | `train:743`, `train:5114` |
| `REFUTED` / `SCOPE` | **1/42** | Multi-period rate scope mismatch (`5 oz/min * 120 min = 600`). | `train:583` |

### Remaining `23/23` `X` & `1/1` `CENSORED_EARLY_STOP`
1. **`invalid_evidence_schema` (`12/156`, down from `34/151`)**:
   - **`8/12`**: Model repeated the exact same `SELF_REF` (`E0 -> E0`) or `FORWARD_REF` (`E0 -> E1`, `E6 -> E9/E10`) on `ATTEMPT_1` because the retry prompt did not enumerate per-equation invalid IDs and allowed prior ID lists.
   - **`2/12`** (+ `1` in `verifier/verify`): Model invented **`P_DIME_CENT`** and **`P_QUARTER_CENT`** (coin-to-cent constants missing from the built-in `P_*` constant table).
   - **`2/12`**: Model invented `V1` / non-existent `D2`.
2. **`student_length` (`8/156 = 5.1%`, vs `9/151 = 6.0%` in `v2.4`)**: All `8` hit `1,713–1,753` completion tokens on verbose self-verification loops (`Llama-3.1-8B-Instruct`). Note that `5.1%` alone already touches the `5.0%` `X` gate on `n=156`.
3. **`INVALID_REVIEW` (`3/156 = 1.9%`)**: `2` `UNKNOWN_ENUM` (`ATTEMPT_0`) + `1` `INVALID_REFERENCE` (`P_DIME_CENT` on `ATTEMPT_1`).
4. **`CENSORED_EARLY_STOP` (`1/156 = 0.64%`, `train:1995 D0_DIAG`)**: Runtime stopped early as provisional `C` on a boxed answer backed by `D4` (`O1..O5 = PROVEN`, `O6 = REFUTED`), while offline adjudication marked `CENSORED_EARLY_STOP` (`adjudication_complete = False`).

---

## 4. Recommended `v2.5` Next Steps (Before Launching Full Wave 4 Pilot)

We are holding compute idle (`0` NPUs occupied) until we align on `v2.5` fixes targeting all remaining Stage 1 gate blockers cleanly in one pass:
1. **Symbolic Ledger & Fact Anchors (targets `29/42` Unknowns)**:
   - Add English tens/compound number words (`twenty`..`ninety`, e.g. `forty`) and implicit `100%` baseline to `_fact_anchors()`.
   - Allow algebraically equivalent reciprocal division (`x / k`) to bind to unit-fraction facts (`1/k`, e.g. `half`, `1/3`) without `LEXICAL_SCOPE` refutation.
   - Fix span extraction for chained equalities with inline units (evaluate clean numeric tail `5 * 2 = 10` instead of `UNVERIFIED_CHAIN`) and verbal-LHS algebraic setups (`var + 5 = 20` instead of slicing `'+ 5 = 20'` as `ARITHMETIC`).
   - Pair per-unit denominators (`oz/piece`, `oz/plate`) and multiplicative compound-rate cancellations (`tablets/day * days/week -> tablets/week`).
2. **Evidence Retry Specificity & Coin Constants (targets `12/23` `X` + `16` `X -> Unknown` cascades)**:
   - Pass exact per-equation invalid IDs and allowed prior IDs (`F*`, `D*`, `E0..E{k-1}`, `P_*`, `UNKNOWN`) in `build_schema_retry_instruction()` so `ATTEMPT_1` repairs to real IDs rather than repeating self/forward refs or falling back to `UNKNOWN`.
   - Register standard US coin conversion constants (`P_PENNY_CENT`, `P_NICKEL_CENT`, `P_DIME_CENT`, `P_QUARTER_CENT`, `P_DOLLAR_CENT`) in `P_*`.
3. **Student Length Gate (`5.1%` vs `5.0%` threshold)** & **4th-Card Judge (`Mistral-Small-24B` `UNLOCKABLE_OBSERVATION` on Unicode evidence)**:
   - Decide whether to tighten student turn conciseness (or budget `student_length` separately from verifier schema `X`), and whether to add a Unicode-tolerant evidence fixture / normalization if we want `Mistral-Small-24B` certified as the 4th-card cross-family judge.
