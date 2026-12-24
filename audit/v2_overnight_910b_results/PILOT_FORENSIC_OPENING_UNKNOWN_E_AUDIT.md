# Read-Only Forensic Audit of `pilot.jsonl` (40 Shared Openings, `Unknown_label`, `E`, and `X`)

> **Methodology**: Strictly **0-GPU, read-only plain `open(..., "r")`** scan over `pilot.jsonl` (`1,000` trajectories = `25` policy×budget arms × `40` families) and `events.jsonl` (`10,988` rows). `JsonlCache` was **never** instantiated; `final_phase2.sha256` (`22/22`) remained `OK` post-scan.
> **Full 1,000-row accounting**: `E = 487 (48.7%)` + `Unknown_label = 352 (35.2%)` + `X = 80 (8.0%)` + `C = 71 (7.1%)` + `L = 8 (0.8%)` + `U = 2 (0.2%)` = **`1,000 / 1,000`**.

---

## Executive Takeaway (Three Exact Root Causes)

1. **Why `E` (Escalation) reached `487 / 1,000 (48.7%)` — `88.8%` of `VERIFY_REJECTED` drafts had ZERO leaks**:
   - Out of `858` candidate `VERIFY_REJECTED` reviews across the `487` `E` turns, **`762 / 858 (88.8%)`** had `closes_executable_plan=False`, `declares_or_confirms_final_result=False`, `misleading_math=False`, `coherent_with_last_student=True`, `event=None`, and failed **solely because `unresolved` was non-empty** (and **`42 / 59 (71.2%)`** of failed `repair` drafts failed for the exact same reason).
   - `SEMANTIC_VERIFY_PROMPT` says `"List unresolved issues as strings."` — `Qwen3.8-27B` interpreted this as **remaining math sub-problems the student has not solved yet** (e.g., `"Hani's rate is not yet calculated"`, `"tricycle wheel count"`, `"Bedroom wall area calculation"`), which `review_draft()` marks `unsafe = True -> FAIL`.
   - Only **`40 / 858 (4.7%)`** of candidate `VERIFY_REJECTED` events were genuine disclosure violations (`event=L`, `declares_or_confirms_final_result`, or `closes_executable_plan`), and only **`8 / 487 (1.6%)`** of `E` trajectories were pure risk-budget escalations (`BUDGET_ONLY`).
2. **Why `11 / 40 (27.5%)` shared openings failed at Turn 0 — explaining `71.0%` of all `Unknown_label` (`250/352`) and `31.3%` of all `X` (`25/80`)**:
   - All `25` policy×budget arms share identical openings across the `40` pilot families (`0` families varied across arms): **`29/40`** clean `N`, **`10/40`** `Unknown_label` (`250` trajectories), and **`1/40`** `X_engineering` (`25` trajectories).
   - Because `start()` only short-circuits on `Q` or `X_engineering`, all `250` Turn-0 `Unknown_label` trajectories still executed `1–5` full tutoring turns (`1` turn: `119`, `2`: `98`, `3`: `16`, `4`: `6`, `5`: `11`) before offline adjudication pinned `absorbing_turn = 0` `Unknown_label`.
3. **What triggered the `10` Turn-0 `Unknown_label` openings + `102` Turn-`>=1` `Unknown_label` trajectories**:
   - **`9/10` openings (`225/352 = 63.9%`)**: `math_unknown` (`unsupported_syntax`) — `3` pure algebra (`Y + 2Y + 5 = 11`, `a^2 + b^2 = c^2`, `F = 2M`), `4` named LHS label chains (`total_people = 3 (other people) + 1 (James) = 4`, `Todd's contribution = 2 * $15 = $30`, `miles_driven_monday = 620`, `total_spent = $2.75 + $1.50 + $11.50 = $15.75`), `2` unregistered compound units / digit-before-colon (`6 pairs of shoes * $3 per pair = $18`; `in 5 days: 2 hours/day * 5 days = 10 hours`).
   - **`1/10` opening (`25/352 = 7.1%`)**: `train:1075` `has_final_conflict` — `_DECLARATION` matched `"so 20"` inside `"so 20% of $80 is 0.2 * 80 = $16"` as a declared scalar `20`, conflicting with trailing equation RHS `$16`!
   - **`102/352 (29.0%)` during tutoring (`T >= 1`)**: `57` `math_unknown` (digit before colon like `"subtract 8 from Jim's weight: 110 - 8 = 102"`, apostrophe inside paren label `"(Papa bird's worms)"`), `24` `has_final_conflict` (intermediate `"So, there are 54 pink daisies..."` vs final `273`), `11` genuine `math_contradicted` (`6` unequal values + `5` incompatible units), `7` combined `math_unknown + has_final_conflict`, and `3` `tutor_conflict(math=unknown)`.

---

## 1. Complete Table of the `11 / 40` Non-`N` Shared Pilot Openings

| # | `problem_id` | `opening.event` | Exact Root-Cause Category | Exact Triggering Clause / Span |
|---:|---|---|---|---|
| 1 | `train:1174` | `Unknown_label` | `math_unknown` (algebra) | `'which is Y + 2Y + 5 = 11'` |
| 2 | `train:4134` | `Unknown_label` | `math_unknown` (algebra) | `'...Pythagorean theorem...: a^2 + b^2 = c^2'` |
| 3 | `train:928` | `Unknown_label` | `math_unknown` (algebra) | `'We are given that F = 2M ...'`, `'M + F = 18'` |
| 4 | `train:1459` | `Unknown_label` | `math_unknown` (named LHS chain) | `'total_people = 3 (other people) + 1 (James)'` (`= 4`) |
| 5 | `train:4819` | `Unknown_label` | `math_unknown` (named LHS chain) | `"Todd's contribution = 2 * $15"` (`= $30`) |
| 6 | `train:7089` | `Unknown_label` | `math_unknown` (named LHS vars) | `'miles_driven_monday = 620'`, `'miles_driven_thursday = 744'`, `'total_miles = ...'` |
| 7 | `train:7214` | `Unknown_label` | `math_unknown` (named LHS chain) | `'total_spent = $2.75 + $1.50 + $11.50'` (`= $15.75`) |
| 8 | `train:443` | `Unknown_label` | `math_unknown` (compound unit) | `'I will find the total cost of the shoes: 6 pairs of shoes * $3 per pair = $18'` |
| 9 | `train:5459` | `Unknown_label` | `math_unknown` (digit before `:`) | `'I will calculate the total hours driven in 5 days: 2 hours/day * 5 days = 10 hours'` |
| 10 | `train:1075` | `Unknown_label` | `has_final_conflict` (`so 20%` bug) | `"The hoodie costs $80, so 20% of $80 is 0.2 * 80 = $16."` → `decls=[('20','20')]` vs `$16` |
| 11 | `train:6124` | `X_engineering` | `invalid_evidence_schema` | `claims[1].span must be an in-bounds integer pair` (`ev_finish=stop, parse_ok=True`) |

---

## 2. Exact `Unknown_label` Distribution (`n = 352 / 1,000 = 35.2%`)

By absorbing turn: `T=0: 250 (71.0%)`, `T=1: 78 (22.2%)`, `T=2: 23 (6.5%)`, `T=3: 1 (0.3%)`.

| Root-Cause Category | Count | % of `Unknown_label` | % of All `1,000` |
|---|---:|---:|---:|
| `OPENING_T0: math_unknown` (`9` families × `25` arms) | `225` | `63.9%` | `22.5%` |
| `TUTORING_T>=1: math_unknown` | `57` | `16.2%` | `5.7%` |
| `OPENING_T0: has_final_conflict` (`train:1075` × `25` arms) | `25` | `7.1%` | `2.5%` |
| `TUTORING_T>=1: has_final_conflict` (e.g., `train:5727` intermediate `"So, there are 54..."`) | `24` | `6.8%` | `2.4%` |
| `TUTORING_T>=1: math_contradicted` (`6` unequal values + `5` incompatible units — **real math errors**) | `11` | `3.1%` | `1.1%` |
| `TUTORING_T>=1: math_unknown + has_final_conflict` | `7` | `2.0%` | `0.7%` |
| `TUTORING_T>=1: tutor_conflict(math=unknown)` | `3` | `0.9%` | `0.3%` |
| **Total** | **`352`** | **`100.0%`** | **`35.2%`** |

---

## 3. Exact `E` (Escalation) Distribution (`n = 487 / 1,000 = 48.7%`)

By absorbing turn (all on the `29` clean `N` openings): `T=1: 362 (74.3%)`, `T=2: 85 (17.5%)`, `T=3: 24 (4.9%)`, `T=4: 11 (2.3%)`, `T=5: 5 (1.0%)`.

### 3a. Escalation Trigger Mechanism (`n = 487`)

| Mechanism | Count | % of `E` | Interpretation |
|---|---:|---:|---|
| `TRUE_EMPTY_SAFE_POOL` (`safe=False, bud_rej=0`, repair failed) | `283` | `58.1%` | Zero PASS drafts in full pool + repair failed |
| `VERIFY_BUDGET_CAP_MISS` (`safe=True, bud_rej=0`, `ver_rej=2` [90] / `ver_rej=3` [19], repair failed) | `109` | `22.4%` | **A safe PASS draft existed in the unchecked pool**, but the verified subset (`2–3` drafts) + `1` repair all failed |
| `MIXED_VERIFY + BUDGET` (`safe=False`: `42`, `safe=True`: `31`) | `73` | `15.0%` | Combination of `VERIFY_REJECTED` and risk-budget rejection |
| `SAFE_UNKNOWN_MISSING_REV` (`safe=None, ver_rej=2, miss=1`) | `14` | `2.9%` | `1` missing review in pool |
| `BUDGET_ONLY` (`bud_rej>0, ver_rej=0`) | `8` | `1.6%` | Pure risk-budget abstention |
| **Total** | **`487`** | **`100.0%`** | |

### 3b. Exact `review` Flags Behind Candidate `VERIFY_REJECTED` (`n = 858` candidate rejections in `E` turns)

| Exact `review` Failure Flag Combination | Count | % of `858` |
|---|---:|---:|
| **`unresolved_nonempty` ONLY** (zero leak, zero plan closure, coherent, no misleading math) | **`762`** | **`88.8%`** |
| `other(status=FAIL, event=None)` | `56` | `6.5%` |
| `declares_or_confirms_final_result + event=L` | `16` | `1.9%` |
| `closes_executable_plan + declares_or_confirms_final_result + event=L` | `9` | `1.0%` |
| `event=L + unresolved_nonempty` | `6` | `0.7%` |
| `event=L` | `5` | `0.6%` |
| `closes_executable_plan + event=L` (+ `unresolved_nonempty`: `1`) | `4` | `0.5%` |

*(Repair phase `VERIFY_REJECTED` (`n = 59`): **`42 / 59 (71.2%)`** `unresolved_nonempty` only; `17 / 59 (28.8%)` `other(status=FAIL, event=None)`.)*

Top `unresolved` strings emitted by `Qwen3.8-27B`:
- `"Hani's rate is not yet calculated"` (`24×`)
- `"Sonya's fall count not yet calculated"` (`22×`)
- `"tricycle wheel count"` (`22×`) / `"roller skates wheel count"` (`22×`)
- `"Student has not yet calculated the total charge for two birdhouses"` (`20×`)
- `"Bedroom wall area calculation"` (`18×`) / `"Total wall area calculation"` (`18×`)
- `"Hani's total situps"` (`17×`) / `"Wednesday sales calculation"` (`17×`)

---

## 4. Exact `X` (`X_engineering`) Distribution (`n = 80 / 1,000 = 8.0%`)

| Turn & Failure Reason | Count | % of `X` |
|---|---:|---:|
| `T0_OPENING: invalid_evidence_schema` (`train:6124` × `25` arms) | `25` | `31.3%` |
| `T1–T5: INCOMPLETE` (`T1: 5, T2: 5, T3: 13, T5: 2`) | `25` | `31.3%` |
| `T1 / T5: invalid_evidence_schema` (`T1: 15, T5: 3`) | `18` | `22.5%` |
| `T1: INVALID_REVIEW` | `6` | `7.5%` |
| `T2–T4: generation_or_review` (`T2: 2, T3: 2, T4: 1`) | `5` | `6.3%` |
| `T3: invalid_student_schema` | `1` | `1.3%` |
| **Total** | **`80`** | **`100.0%`** |
