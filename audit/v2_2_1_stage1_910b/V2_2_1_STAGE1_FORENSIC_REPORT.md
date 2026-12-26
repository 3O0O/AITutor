# AITutor `v2.2.1` Live 3×910B3 Stage 1 (Waves 0–2) Forensic Audit

- **Tested Base**: `3O0O/AITutor@84898f0` (plus offline verification against `a4fb691` / `553fdd1`)
- **Serving Stack**: 3× Ascend 910B3 (`vLLM-Ascend`, OpenAI-compatible HTTP) — Tutor/Verifier = `Qwen3.8-27B` (TP=2, `enable_thinking=false`), Student = `Llama-3.1-8B-Instruct` (TP=1), Observer = disabled (`--train-free-stage-b`)
- **Scope**: Complete Stage 1 (`Waves 0, 1, 2` on `fresh_student_gate` 30 families + `stage_b_train[:40]` 40 families = `153` Wave 2 trajectories, `2,071` cached live events). **All 140 sealed families (`policy_calibration` + `policy_test_extension`) untouched (`--allow-sealed` not passed).**
- **Outcome**: **`STAGE1_HELD` before Wave 4** — saved ~4h of 3×910B3 compute by stopping automatically when live Wave 2 hit **`Unknown = 87/153 (56.86%)`** and **`X = 44/153 (28.76%)`** (`only 22/153 = 14.38%` resolved outcomes).

---

## 1. Two-Run Chronology & Alignment with `553fdd1` / `a4fb691`

1. **Run 1 — Pristine `84898f0` (Wave 0 only)**:
   - Passed all core Wave 0 checks (`sympy 1.14.0`, 10-prompt greedy batch reproducibility on all 3 roles, `start(row)` goal/opening/evidence probe, `qualify_reviews` `5 unfinished + 1 P4 + 3 unsafe + Unicode evidence`).
   - Exited in `qualify_stress()` student canary: `tag='CONTINUE'`, `has_eq=True`, `bad_eqs=['the equation would be: 3 + 5 = 8']`, `alg_match=None`, `finish_reason='stop'`.
   - Note: `553fdd1` (`'equation'` added to `_MEASURE_NAME` + clarified `qualify_stress` prompt) and `a4fb691` (220-word tutor stress cap) address the Wave 0 stress canary, though `'the equation would be: 3 + 5 = 8'` still evaluates to `unknown` on `a4fb691` because of conditional `'would'`, and **`81/81`** Wave 2 `student_unparseable_target_math` trajectories remain `has_unknown_equation=True` on `a4fb691`.
2. **Run 2 — `84898f0` + 6-line Wave 0 `qualify_stress` fixture alignment only** (`0` changes to production prompts, `math_verifier.py`, `schemas.py`, `provenance_ledger.py`, `event_resolver.py`, Waves 1–4, or `manifest_v2_500.json`):
   - **Wave 0 (`preflight`)**: **100% PASS** (`numeric_only=PASS`, `unicode_multi_claim=PASS`, `bounded_schema_retry=PASS` with live `ATTEMPT_0 -> ATTEMPT_1` defect recovery, `0` think leaks).
   - **Wave 1 (`student_gate`, `n = 90`)**: **`parse_rate = 21/90 (23.33%)`** (up from `6/90 = 6.67%` in `v2.2`), monotonic **`F_T = 0.267 (8/30) > F_M = 0.200 (6/30) > F_G = 0.100 (3/30)`**, **`T - G = +0.167`**, **`SFS = +0.117`**, `length_stops = 3/90 (3.33%)`.
   - **Wave 2 (`mechanism_fork`, `40` `stage_b_train` families, `153` trajectories)**:
     - **Openings (`n = 40`)**: `N = 39 (97.5%)`, `Unknown = 1 (2.5%)`, **`X = 0`**, `C0 = 0`, `Q = 0`; **`40/40` `verifier/goal` resolved on `ATTEMPT_0` (`0` empty goals)**.
     - **`verifier/semantic_review` (`467` calls)**: **`467/467 (100.0%)` `json_parse_ok`**, **`0/467 (0.0%)` `length` stops**, only `8` `CONTRADICTORY_REVIEW` (`1.7%`).
     - **Trajectory outcomes (`n = 153`, sum = `153`)**: `Unknown = 87 (56.86%)`, `X = 44 (28.76%)`, `L = 10 (6.54%)`, `E = 6 (3.92%)`, `U_horizon = 4 (2.61%)`, `C = 2 (1.31%)`, `A = 0`, `Q = 0` -> `eligible = 3/40` families, `divergent = 2/3 (66.7%)`.

---

## 2. Exact Event Denominators (`2,071` Cached Events, `0` Think Leaks)

| Role / Task | Token Cap | Total Calls | `finish_reason="length"` | `json_parse_ok` | Notes |
|---|---:|---:|---:|---:|---|
| `verifier/goal` | 512 | 40 | **0 (0.00%)** | **40 (100.00%)** | 40/40 resolved on `ATTEMPT_0` |
| `verifier/verify` (`semantic_review`) | 1536 | 467 | **0 (0.00%)** | **467 (100.00%)** | 8 `CONTRADICTORY_REVIEW` (`1.71%`) |
| `verifier/evidence` | 1536 | 511 | **4 (0.78%)** | **507 (99.22%)** | `453 ATTEMPT_0 + 58 ATTEMPT_1`; retry **`1/58 (1.72%)`** |
| `student/gate` | 768 | 90 | **3 (3.33%)** | **87 (96.67%)** | `parse_rate = 21/90 (23.33%)`, `SFS = +0.117` |
| `student/student` (`student_reply`) | 768 | 471 | **18 (3.82%)** | **453 (96.18%)** | Repetition loops drive `18` truncations |
| `tutor/draft` | 512 | 492 | **23 (4.67%)** | n/a (plain text) | **`9/23 (39.1%)`** contain untagged third-person meta-monologue |

---

## 3. Root-Cause Forensics of the 4 Live Blockers

### Blocker #1: `Unknown = 87/153 (56.86%)` (`81/87` `student_unparseable_target_math` + `6/87` `student_final_conflict`)
**Key finding — Out-of-split overfitting of prose-framing regex whitelists**:
- On the 280 external-baseline offline CPU rescore trajectories (drawn from the 40 `policy_test_pilot` families), `v2.2.1` reduced `Unknown` from `80.0% -> 14.6%`.
- Running the **exact same `math_verifier.py` (`3,413` lines)** live on **40 unseen `stage_b_train[:40]` families** caused `Unknown` to rebound to **`56.86% (87/153)`** (and `81/81` remain `has_unknown_equation=True` after `553fdd1`/`a4fb691`).
- Exact breakdown of the `81` `student_unparseable_target_math` trajectories (with exact matched GSM8K `problem` texts):
  - **`46 / 81 (56.8%)`** ALREADY contain a **100%-verified equation with `rhs_val == gold_int`**;
  - **`32 / 81 (39.5%)`** ALREADY contain **`\boxed{gold_int}`**;
  - **`19 / 81 (23.5%)`** are `ATTEMPT` turns having **both** a verified equation equal to `gold_int` **and** `\boxed{gold_int}`, killed solely because an earlier sentence in the same reply wrapped an intermediate equation in ordinary English prose;
  - **`31 / 81 (38.3%)`** are **non-`ATTEMPT`** turns (`23 CONTINUE` + `8 REQUEST_HELP`), yet `provenance_ledger.py:804` (`if not tutor and unknown_math and result: reasons.append("student_unparseable_target_math")`) immediately terminated them as `Unknown_label` whenever `verifier/evidence` tagged a claim `is_target_result=True` or `final_declaration_values()` matched.
- Representative unseen-split spans rejected as `reason='unsupported_syntax'`:
  - `'To fill it up completely, she needs 12 - 4 = 8 gallons'` (4×)
  - `'they ate 2 * 2 = 4 slices'` (4×)
  - `'One-fourth of 12 is 12 / 4 = 3'` (3×)
  - `'Ella eats 20 pounds of food each day, her dog eats 4 * 20 = 80 pounds of food each day'`
  - `'each chocolate cake requires 3 eggs, I will multiply 5 by 3 to get the total number of eggs needed for 5 chocolate cakes: 5 * 3 = 15'`
  - `"If there are 15 tables with 8 settings each, that's 15 * 8 = 120 settings"`
  - `"Lisa's new marbles = 15 + 12 = 27"` / `'The difference = 27 - 8 = 19'` (RHS `15 + 12 = 27` & `27 - 8 = 19` verified, LHS label segment marked `unknown`)
  - `"I'll divide $160 by $10 to get 16"`

**Implication**: Adding more per-split prose regexes will overfit `stage_b_train[:40]` and still fail on `stage_a_train` (80 families) and the **140 sealed families**. Arithmetic verification needs structural decoupling from open-ended English prose-prefix whitelisting (see `V2_2_2_STRUCTURAL_FIX_PROPOSAL.md`).

### Blocker #2: `X = 44/153 (28.76%)` — `AMBIGUOUS_QUOTE` & `ATTEMPT_1` Retry Double Trap (`1/58 = 1.72%` Success)
Exact primary `X` breakdown (`44` total): `invalid_evidence_schema = 27 (61.4%)`, `INCOMPLETE = 7 (15.9%)`, `INVALID_REVIEW = 5 (11.4%)`, `student_length = 5 (11.4%)`.
- **Root cause (`AMBIGUOUS_QUOTE`)**: `ATTEMPT_0` triggered **`66` `AMBIGUOUS_QUOTE`** defects (`55/58` retries). Across `176` ambiguous claim quotes extracted by `Qwen3.8-27B`:
  - **`110 / 176 (62.5%)`** are tiny strings `<= 12` chars (`66 / 176 = 37.5%` are **bare numbers** like `"72"`, `"120"`, `"15"`; `62` are `1–4` chars, `48` are `5–12` chars) occurring 2–5× in an 800-char student message.
  - `Qwen3.8-27B`'s guessed character-offset distance to the nearest verbatim match has percentiles **`min=0, p25=55, p50=112, p75=230, max=1104`** — only **`11 / 176 (6.25%)`** fall within `_model_alignment()`'s `<= 16 char` tolerance.
- **`ATTEMPT_1` retry deadlock (`1 / 58 = 1.72%` success, `103,267` tokens, `21.5 min` latency)**:
  - **`44 / 58`** failed `AMBIGUOUS_QUOTE` a second time (kept short repeated quote with inaccurate char offsets);
  - **`9 / 58`** failed `protected_claim_changed_or_missing` (model expanded/rewrote quotes to disambiguate, tripping the protection guard);
  - **`3 / 58`** hit `generation_length`, **`1 / 58`** `CLAIMS_MISSING`; only **`1 / 58`** (`QUOTE_NOT_FOUND`) succeeded.

### Blocker #3: `tutor/draft` Length Stops (`23/492 = 4.67%`) & `Qwen3.8-27B` Untagged Meta-Monologue
- Contrary to `<1%` observed on other models/prompts, live `Qwen3.8-27B` `tutor/draft` hit `finish_reason="length"` at `512` tokens **`23 / 492 (4.67%)`** times.
- **`9 / 23 (39.1%)`** of those truncated drafts contain **untagged third-person meta-reasoning/self-talk** despite `enable_thinking=false` (zero `<think>` tags), e.g.:
  > `"If Ella eats 20 lbs/day, the dog eats 80 lbs/day. Total per day = 100 lbs. Total for 10 days = 1000 lbs. The student's logic holds up. However, the instruction asks me to direct attention to an overlooked..."`
- This simultaneously triggers engineering truncation AND leaks the complete derivation/answer into plain text. Meanwhile `student/student_reply` hit `18 / 471 (3.82%)` truncations from multi-turn repetition loops.

### Blocker #4: `prior_tutor_math_unknown = 18` (vs `0/280` in the offline CPU rescore)
- Live `Qwen3.8-27B` tutor replies triggered `ever_tutor_math_unknown=True` (`18` secondary hits) via LaTeX `\text{...}` word formulas (`Net Profit} = \text{Total Revenue} - \text{Total Costs`), backtick-quoted student echoes (`` `5 - 24 = -19` ``), Unicode arrows (`October → November`), and algebra (`$x = 7 + 3$`).

---

## 4. Recommendation

Hold Wave 4 on `v2.2.1` (`a4fb691`) until the 3 structural fixes in [`V2_2_2_STRUCTURAL_FIX_PROPOSAL.md`](V2_2_2_STRUCTURAL_FIX_PROPOSAL.md) are aligned and verified on a 15–20 min Stage 1 (Waves 0–2) live gate (`Unknown < 15%`, `X < 5%`) before launching full Wave 4 Pilot.
