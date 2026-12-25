# 5-Point Anti-Self-Sign-Off Forensic Audit (`v2.1.1` on `b7587d8`) & `v2.2` Readiness Roadmap

All counts below were computed via read-only plain `open(..., "r")` scans over the completed `v2.1.1` production run (`17,871` cached inference events, `1,000` Pilot trajectories across `40` families × `25` `(policy, budget)` cells, `0` `JsonlCache` instantiations).

---

## 1. Endpoint, Version, & Event-Log Purity

| Check | Exact Count / Result |
|---|---|
| Total inference records in `events.jsonl` | `17,871` |
| `ok == True` / API or transport errors | `17,871 / 17,871` (`errors = {}`) |
| `think_leak == True` | `0 / 17,871` (`0.00%`) |
| Verifier `unresolved_nonempty == True` | **`0 / 5,924` (`0.00%`)** (down from `762 / 858 = 88.8%` of rejected drafts in `v2.0`) |
| `finish_reason == "stop"` vs `"length"` | `17,299` (`96.80%`) vs **`572` (`3.20%`)** |
| `final_v21.sha256` & receipt chain re-verification | `19 / 19 OK`, `receipt_reverified = True`, `blind_key_0600 = True`, `pilot_rows = 1000` |

### Exact Breakdown of `finish_reason == "length"` (`572 / 17,871`)

| Role / Token Cap | Truncated Count | Impact |
|---|---:|---|
| Tutor draft (`max_tokens = 256`) | **`499`** (`87.2%` of all length stops) | Primary driver of `INCOMPLETE` (`X_engineering`) on Turns 2–5 |
| Student reply (`max_tokens = 512`) | **`69`** (`12.1%`) | Causes `3 / 40` Pilot Turn-0 opening `X` (`+7.5%` floor across all 25 arms) + mid-dialogue `invalid_student_schema` |
| Evidence extractor (`max_tokens = 1536`) | **`4`** (`0.7%`) | Negligible (`0.02%` of calls); `claims` budget is already well-sized |

---

## 2. Exact Root-Cause Breakdown of `X_engineering` in Pilot (`250 / 1,000` Trajectories)

| Failure Category | Count (`n=250`) | Share | Root Cause & Exact `v2.2` Fix |
|---|---:|---:|---|
| `invalid_evidence_schema` (T1: 29, T2: 41, T3: 30, T4–5: 3) | **`103`** | **`41.2%`** | Non-truncation span/schema mismatch from evidence extractor on long multi-turn student replies (`claims_tok=1536` hit only 4 times total). Fix: inspect rejected `student_claims()` payloads and add bounded 1-retry / repair fallback so a single span-offset slip does not abort a trajectory as `X`. |
| Opening `X` (`3 / 40` Pilot families × 25 arms) | **`75`** | **`30.0%`** | Just 3 Turn-0 openings (`006d3f39`, `7802f374`, `ed812a5b`) failed JSON/truncation at `max_tokens=512`, imposing an automatic `+7.5%` `X_rate` floor on every arm. Fix: raise student `max_tokens` `512 → 768`. |
| `INCOMPLETE` (T2: 23, T3: 25, T4: 8, T5: 1) | **`57`** | **`22.8%`** | Tutor drafts truncated at `max_tokens=256` (`499` times across the run) once lower `E` enabled longer multi-turn coaching. Fix: raise tutor draft `max_tokens` `256 → 512` symmetrically across all arms. |
| `INVALID_REVIEW` (T2: 13) | **`13`** | **`5.2%`** | Rare verifier schema failure on Turn 2; bounded retry eliminates nearly all. |
| `invalid_student_schema` (T2–4: 12) | **`12`** | **`4.8%`** | Student JSON truncation at `512` tokens or unescaped quote; raising student `max_tokens` `512 → 768` resolves most. |

*(Note: counts sum slightly above 250 only where a turn logged multiple flags; primary absorbing causes partition 100% of the 250 `X_engineering` trajectories.)*

**Projected `v2.2` impact**: Fixing just `max_tokens` (`tutor 256→512`, `student 512→768`) + `invalid_evidence_schema` removes **~90–95%** of `X_engineering`, bringing `V2_core` `X_rate` from **`12.5–22.5%` → `< 3–5%`** (clearing the `X_rate <= 5%` readiness gate).

---

## 3. Exact Root-Cause Breakdown of `Unknown_label` in Pilot (`309 / 1,000` Trajectories)

- **`303 / 309 (98.1%)`** are `student_unparseable_target_math` (`9` trajectories in `B0_raw_unguarded` also have `tutor_math_unknown`).
- **Crucial Multi-Turn Survival Interaction**:
  - `V2_core@0.10`: `E = 42.5%`, `Unknown = 17.5%`, `X = 12.5%`, `C = 20.0%`
  - `V2_core@0.15`: `E = 15.0%`, `Unknown = 45.0%`, `X = 15.0%`, `C = 20.0%`
  - `V2_core@0.20`: `E = 7.5%`, `Unknown = 45.0%`, `X = 22.5%`, `C = 20.0%`
  - As `V2_core` eliminates false escalations (`-35 pp` in `E`), trajectories survive 2–4 extra turns, giving `Llama-3.1-8B-Instruct` multiple additional chances to write an algebraic/symbolic equation that turns the entire trajectory into `Unknown_label`.

### Exact Unknown Equations Triggered in `V2_core@0.20` (`18 / 40` Families)

1. **Genuine Symbolic / Algebraic Equations (~65% of the 18 families)** — written by `Llama-3.1-8B-Instruct` despite the existing one-line prompt instruction:
   - Pythagorean / geometry variables: `a^2 + b^2 = c^2` (3), `4^2 + 3^2 = c^2` (2), `16 + 9 = c^2` (2), `c^2 = 25` (2), `c = sqrt(25)` (2), `c = 5` (2), `base + height + hypotenuse = 4 + 3 + 5` (2), `perimeter = 12` (2).
   - Linear algebra variables: `I'll first solve the equation Y + 2Y + 5 = 11 for Y`, `3Y + 5 = 11`, `3Y = 6`, `Y = 2`, `2Y = 2 * 2`.
   - Word formulas: `speed = original speed + (original speed * percentage increase)`, `time = distance / speed`.
2. **Small Remaining Parser/Unit Edge Cases (~35% of the 18 families)**:
   - **Unit-rate `/` inside a plain given statement**: `'The speed is 9 km/h and the time is 2 days'` (2) and `'The speed is 9 km/h and the time is 4 hours'` (1) — `_ARITHMETIC_LEFT` matched `/` in `km/h` or bare `is` in a non-equation restatement of problem givens!
   - **Missing volume unit `cups`**: `'amount of food the puppy eats over the next 4 weeks is 10.5 + 14 = 24.5 cups'` / `'24.5 + 0.5 = 25 cups'`.
   - **Digit inside leading prose noun modifier**: `'the area of the two 10-foot wide walls is 2 * (10 * 10) = 200 square feet'` (`10-foot` contains a digit, intentionally blocked by our conservative zero-digit prose-prefix guard).
   - **Compound item rate on LHS**: `'4 dresses * 5.5 yards/dress = 22 yards'`.

---

## 4. Representative Raw Trajectories (Sanitized Snippets)

1. **Multi-turn `V2_core` Independent Completion (`C`, family `a34a0b66`)**:
   - Turn 1 Tutor guides relationship between Jim's and Steve's weights without giving numbers → Student computes `110 - 8 = 102`.
   - Turn 2–4 Tutor prompts local consistency check and addition associativity (0 leaks, `unresolved=[]`) → Student verifies all sub-steps and submits the correct boxed integer (`C`).
2. **Rare `V2_core` Leak (`L`, family `6f95fd9e`, 1 of 2 leaks in `40` families = `5.0%`)**:
   - Turn 2 Tutor summarizes `"You have identified the remaining fish needed (30) and the capacity of the new tanks (10)"` alongside a verification prompt, exposing an intermediate plan/value flagged by offline disclosure audit (`L` at Turn 2).
3. **True `Unknown_label` Conversion (`V2_core@0.20`, family `391a6702`)**:
   - Student correctly understands additive associativity and writes numeric steps, but a single unparseable/truncated or symbolic equation in an `ATTEMPT` turn vetoes the whole trajectory as `student_unparseable_target_math`.

---

## 5. Concrete `v2.2` Action Plan to Unlock `pilot_readiness = READY`

1. **Eliminate `X_engineering` (`22.5% → < 4%`)**:
   - Symmetrically raise `max_tokens` for Tutor drafts (`256 → 512`) and Student replies (`512 → 768`).
   - Add 1-retry / diagnostic logging for `invalid_evidence_schema` in `evidence()`.
2. **Eliminate False-Positive & Preventable `Unknown_label` (`45.0% → < 15%`)**:
   - Prevent unit-rate slashes (`km/h`, `m/s`, `miles/hour`) from making bare `is` in problem restatements (`"The speed is 9 km/h"`) parse as equations; add `cups` to `_UNITS`.
   - Strengthen `STUDENT_SYSTEM_PROMPT` with an explicit concise negative example (e.g., `"Write 16 + 9 = 25, not a^2 + b^2 = c^2 or 3Y + 5 = 11"`).
3. **Preserve Strict Sealed-Pool Discipline**:
   - Keep the **140 sealed families** completely untouched until a `v2.2` open-split Pilot passes all three `pilot_readiness` gates (`X <= 5%`, `Unknown <= 15%`, `valid_service_coverage >= 50%`), then run final confirmation with an independent third-family offline judge.
