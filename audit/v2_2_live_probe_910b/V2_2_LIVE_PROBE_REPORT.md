# Live 3x910B3 Hardware Probe & Diagnostic Audit of `v2.2` (`1cf9d90`)

> **Scope**: Pre-scale live verification of `3O0O/AITutor@1cf9d90` (`v2.2`) before committing a 4-5h full Wave 4 run.  
> **Hardware**: 3x Ascend 910B3 (TP=2 `Qwen3.8-27B` Tutor/Verifier + TP=1 `Llama-3.1-8B-Instruct` Student, `vllm-ascend` `g15-native`, `workers=16`, `max_num_seqs=16`).  
> **Total Live Telemetry Collected**: **2,026 live events** across two short warm-container probes (Probe 1: pristine `1cf9d90` Waves 0-1, 11 min; Probe 2: candidate `v2.2.2` Waves 0-2, 29 min), plus 0-NPU full `pytest` (`429 passed, 1 skipped` on pristine `1cf9d90`) and 0-NPU replay on prior `v2.1.1` Pilot logs (`1,000` trajectories / `17,871` unique events).  
> **Sealed Data**: Untouched (`0` calls to `policy_calibration` or `policy_test_extension`).

---

## Executive Summary

Probing `v2.2` (`1cf9d90`) on live hardware before running full Wave 4 confirmed **major engineering wins** while catching **four live blockers** that would have immediately aborted Wave 0 or collapsed Wave 1/2 coverage:

1. **Confirmed Live Wins (keep intact)**:
   - Symmetric `TOKEN_CAPS` (`512/768/1536`) nearly eliminated length truncations: `tutor/draft` **`2/486 (0.4%)`** (down from `499` under `256`), `verifier/evidence` **`0/389 (0.0%)`**, `verifier/verify` **`0/484 (0.0%)`**, `verifier/goal` **`0/40 (0.0%)`**, and multi-turn `student/student` **`3/447 (0.7%)`** with **`444/447 (99.3%)`** `json_parse_ok`.
   - `v2.2`'s `STUDENT_SYSTEM_PROMPT` eliminated algebraic variables on live Wave 1: **`0/90 (0.0%)`** rows contained `x/y/z/let`, **`89/90 (98.9%)`** parsed as valid JSON, and only **`1/90 (1.1%)`** hit `length`.
   - `verifier/evidence` first-attempt (`ATTEMPT_0`) schema failure rate fell to **`8/381 (2.1%)`**.
2. **Four Hard Live Blockers Found**:
   - **Blocker 1 (Wave 0 `qualify_stress()` deterministic crash)**: Reproducibly failed (`RuntimeError: student numeric-only generation canary failed`) with **`tag='CONTINUE', has_eq=False, bad_eqs=[], alg_match=None`** because `qualify_stress()` appends the essay instruction outside the dialogue JSON without explicitly instructing `"action_tag": "ATTEMPT"`.
   - **Blocker 2 (Wave 1 `6.67%` & Wave 2 `13.64%` Student parse collapse)**: Even with `0/90` algebra under `v2.2`'s new prompt, pristine `1cf9d90` achieved only **`6/90 (6.67%)`** live Wave 1 `parse_rate` (`75/90` `unknown_equation`, `75/90` `unfinished`, `216/390 = 55.4%` equations marked `unknown`) and **`3/22 (13.64%)`** valid `ATTEMPT` turns in live Wave 2. Moreover, Probe 2 proved that prompting `Llama-3.1-8B-Instruct` to put equations on separate newlines inside JSON **backfires** (causing raw unescaped `\n\r\n` loops and dropping `json_parse_ok` from `89/90` to `60/90`).
   - **Blocker 3 (`ATTEMPT_0 -> ATTEMPT_1` live evidence retry succeeded only `1/8 = 12.5%`)**: `7/8` retries still failed (`4` `OFFSET_OUT_OF_BOUNDS`, `2` `protected_claim_changed_or_missing`, `1` `evidence_erasure`), showing `Qwen3.8-27B` cannot reliably hand-count 0-based Unicode offsets even on retry.
   - **Blocker 4 (`_completed_work` / `_executed_step` & unit edge bugs)**: Live Wave 1 exposed two concrete logic false-rejections on 100%-verified replies (`25 * 1 = 25` filtered as trivial for `"multiply 25 by 1"`; chained `"multiply 2000 by 30 and then divide by 100"`), plus false unit contradictions (`"1 cup = 8 ounces"`, `"42 pizzas * 0.5kg = 21kg"`, `"1kg / 0.5kg = 2 pizzas"`).

---

## 1. Live Probe Results Table

### 1.1 Wave 0 & Wave 1 (`n = 90` Live `Llama-3.1-8B-Instruct` Calls)

| Metric | Pristine `v2.2` (`1cf9d90`) Live | Zero-Blacklist Whitelist `v2.2.1` (Replay on Same 90 Live Rows) | Probe 2 `v2.2.2` Newline-in-JSON Prompt Live (Negative Result) | Reference `v2.1.1` Verifier (Replay on Same 90 Pristine Rows) |
|---|---:|---:|---:|---:|
| Remote full `pytest` (0 NPU) | `429 passed, 1 skipped` | `431 passed, 1 skipped` | `431 passed, 1 skipped` | — |
| Wave 0 `qualify_stress()` | **FAIL** (`tag='CONTINUE'`) | **FAIL** (`tag='CONTINUE'`) | **FAIL** (`tag='CONTINUE', has_eq=False, bad_eqs=[], alg_match=None`) | — |
| Wave 1 `json_parse_ok` | **`89 / 90 (98.9%)`** | `89 / 90` | **`60 / 90 (66.7%)`** (raw `\n\r\n` JSON breakage) | `89 / 90` |
| Wave 1 `length_stops` (`cap=768`) | **`1 / 90 (1.1%)`** | `1 / 90` | `11 / 90 (12.2%)` | `1 / 90` |
| Wave 1 rows with algebra (`x/y/z/let`) | **`0 / 90 (0.0%)`** | `0 / 90` | `0 / 90` | `0 / 90` |
| **Wave 1 `parse_rate` (`ATTEMPT` valid)** | **`6 / 90 (6.67%)`** | **`12 / 90 (13.33%)`** | **`3 / 90 (3.33%)`** | **`57 / 90 (63.33%)`** |
| Wave 1 `F_T / F_G / SFS` | `0.10 / 0.00 / 0.0667` | — | `0.0333 / 0.00 / 0.0333` | — |
| Wave 1 `unknown_equation` | `75 / 90 (83.3%)` | `67 / 90 (74.4%)` | `23 / 90` (masked by `31` `non_attempt_tag` + `30` JSON fails) | `17 / 90 (18.9%)` |
| Wave 1 `unfinished` | `75 / 90 (83.3%)` | `69 / 90 (76.7%)` | `45 / 90` | `14 / 90 (15.6%)` |
| Wave 1 `non_attempt_tag` | `4 / 90 (4.4%)` | `4 / 90` | `31 / 90 (34.4%)` | `4 / 90` |

### 1.2 Live Wave 1+2 Token-Cap & Schema-Retry Telemetry (`1,936` Live Events from Probe 2)

| Role / Task | Cap | Total Calls | `finish_reason="length"` | `json_parse_ok` | Notes |
|---|---:|---:|---:|---:|---|
| `tutor / draft` | `512` | `486` | **`2 (0.4%)`** | N/A (plain text) | Huge fix vs `499` truncations under `256` cap |
| `verifier / evidence` (`ATTEMPT_0`) | `1536` | `381` | **`0 (0.0%)`** | **`381 / 381 (100.0%)`** | Only `8 / 381 (2.1%)` failed schema validation |
| `verifier / evidence` (`ATTEMPT_1`) | `1536` | `8` | **`0 (0.0%)`** | **`8 / 8 (100.0%)`** | **`retry_success = 1/8 (12.5%)`**, **`retry_failure = 7/8 (87.5%)`** |
| `verifier / verify` | `1536` | `484` | **`0 (0.0%)`** | **`484 / 484 (100.0%)`** | `3` `CONTRADICTORY_REVIEW` / `contradictory_target_claim` |
| `verifier / goal` | `1536` | `40` | **`0 (0.0%)`** | **`40 / 40 (100.0%)`** | `100%` clean |
| `student / student` (multi-turn) | `768` | `447` | **`3 (0.7%)`** | **`444 / 447 (99.3%)`** | `421 CONTINUE`, `22 ATTEMPT` (`3/22 = 13.64%` valid under `v2.2`), `1 REQUEST_HELP` |

> **0-NPU Replay Cross-Check on Prior `v2.1.1` Pilot (`1,000` trajectories / `17,871` unique events)**:
> - `81 / 83 (97.6%)` unique `invalid_evidence_schema` events were `v2.2`-retryable (`72` `AMBIGUOUS_QUOTE`, `6` `QUOTE_NOT_FOUND`, `4` `OFFSET_OUT_OF_BOUNDS`, `1` `generation_length`).
> - `18 / 19 (94.7%)` unique `invalid_student_schema` events were `512`-token length truncations (now resolved by the `768` cap).
> - Across all `2,711` unique real student turns (`1,596` `ATTEMPT` turns), pristine `v2.2` scored `ATTEMPT_valid = 134/1,596 (8.40%)` (`273` verified / `2,093` unknown / `49` contradicted), consistent with the `6.67%` live Wave 1 rate.

---

## 2. Forensic Root Causes (With Verbatim Live Examples)

### 2.1 Blocker 1 — Wave 0 `qualify_stress()` Deterministic Crash
In `run_overnight_v2.py` (`qualify_stress`), the student request sends `json.dumps({"problem": ..., "dialogue": [...]})` with the final tutor turn `"How could you check your reasoning with a drawing or a second count?"`, and appends `"\nExplain your count, a drawing and a check in about 430 words. Include a numeric equation on its own line and submit the final answer."` outside the JSON without naming `"action_tag": "ATTEMPT"`.

Live diagnostic output from `Llama-3.1-8B-Instruct`:
```text
tag='CONTINUE', has_eq=False, bad_eqs=[], alg_match=None
text_head='I will recount the cups on the counter and consider the delivery separately. I will draw a simple diagram to visualize the situation.'
```
The model emitted zero algebra and zero malformed equations; it simply answered the tutor's question in dialogue turn 4 with `CONTINUE`.

*(Secondary note: the algebra regex `r"(?i)\blet\s+[a-z]\b|\b[a-z]\s*[=+*/-]|[=+*/-]\s*[a-z]\b"` also false-positives on normal English/Markdown such as `I **counted**`, `Zoë's **café**`, `T-chart`, `2-D`, and `Step 1 - a 3-cup group`.)*

### 2.2 Blocker 2 — Single-Field JSON Prose vs Closed-Whitelist Parser Mismatch
Across the `90` live pristine `v2.2` Wave 1 responses (`390` total equations, **`0/90` algebra**), **`216 / 390 (55.4%)`** equations were marked `unknown`:

| Unknown Equation Category (`n = 216`) | Count | Share | Live Verbatim Example (Pristine `v2.2` Prompt) |
|---|---:|---:|---|
| Colon prose intro (`<clause>: <eq>`) | `60` | `27.8%` | `I already have the earnings from cola: 15*3=45` |
| LHS prose prefix (`<prose> <eq>`) | `53` | `24.5%` | `the correct calculation is 400 + 400 = 800` / `I should have done 2*340=680` |
| Relative clause (`..., which is <eq>`) | `37` | `17.1%` | `I need to add the cost of the paintbrushes, which is 2*5=10` |
| Uncut framing comma clause | `27` | `12.5%` | `For the first tree, I already got 20*.4=8` |
| RHS descriptive noun / PP tail | `22` | `10.2%` | `10*5=50 for the paint` / `22 / 0.5 = 44 pizzas with the flour` |
| Trailing contrastive correction | `14` | `6.5%` | `10*5=50, not 51` |
| Purpose clause (`to get the ...`) | `2` | `0.9%` | `I multiplied 15 and 12 to get the total number of eggs` |
| Other | `1` | `0.5%` | `I need to add 18 and 9 to get the total number of T-shirts` |

Example live pristine Wave 1 Row 09 (100% correct arithmetic, `0` algebra, all 4 equations marked `unknown` by `1cf9d90`):
> `To find the total earnings, I need to calculate the earnings from each type of drink and add them together. I already have the earnings from cola: 15*3=45. For the juice, I need to recalculate the earnings: 12*1.5=18. Now, I need to find the earnings from water: 25*1=25. Finally, I add the earnings from all three types of drinks: 45+18+25=88. Final answer: \boxed{88}.`

And in Probe 2, explicitly telling `Llama-3.1-8B-Instruct` inside `STUDENT_SYSTEM_PROMPT` to put each equation on its own newline **broke JSON escaping** (`json_parse_ok` fell `89/90 -> 60/90` with raw `\n  \r\n\n` loops and `11` length stops) and shifted `action_tag` from `ATTEMPT` to `CONTINUE` (`31/90`). Meanwhile, independent adversarial auditing confirmed that open-ended blacklist regexes in `math_verifier.py` inevitably leak soundness bypasses (see `adversarial_whitelist_findings.md`), whereas strict zero-bypass whitelists only lift live Wave 1 from `6.67%` to `13.33%`.

### 2.3 Blocker 3 — Live `ATTEMPT_1` Evidence Retry (`1/8 = 12.5%` Recovery)
In Probe 2 (`381` `verifier/evidence` calls), `8` failed `ATTEMPT_0` and triggered `ATTEMPT_1`. Only **`1/8`** succeeded; the `7` failed retries broke down as:
- `4/7`: `OFFSET_OUT_OF_BOUNDS` (model copied a real verbatim quote from `latest_student` but miscounted 0-based Unicode character indices again);
- `2/7`: `protected_claim_changed_or_missing` (adjusting one broken span slightly altered an earlier valid claim);
- `1/7`: `evidence_erasure` (returned `{"claims": []}`).

### 2.4 Blocker 4 — Concrete `_completed_work` & Unit Edge Cases
Two live Wave 1 rows had **100% `verified` math** yet were falsely rejected as `unfinished`:
- **Row 10 (`* 1` filtered as trivial)**: `"Now I need to multiply 25 (number of water bottles) by 1 (price of each water bottle). 25 * 1 = 25. ... 45 + 18 + 25 = 88. Final answer: \boxed{88}."` — `_completed_work` drops `25 * 1 = 25` because `_nontrivial` marks `* 1` trivial, causing `_executed_step` to claim `"multiply 25 by 1"` was unexecuted.
- **Row 79 (chained 2-step verb pivot)**: `"I will multiply 2000 by 30 and then divide by 100. 2000 * 30 = 60000, then 60000 / 100 = 600."` — `_executed_step` extracts `['2000', '30', '100']` and requires all three inside the single multiplication equation.
- **False unit contradictions (seen in Wave 2 logs)**: `"1 cup = 8 ounces"` (colloquial cooking elision of `fluid`), `"42 pizzas * 0.5kg = 21kg"`, and `"1kg / 0.5kg = 2 pizzas"` are flagged `contradicted` (`incompatible_units`) instead of `unknown`, injecting spurious `student_math_error = True`.

---

## 3. Recommended Protocol-Level Resolution for `v2.2.1` (Before Full Wave 4)

Rather than chasing prose wrappers with brittle regex blacklists or newline-in-JSON prompts, three small protocol-level decisions cleanly resolve all four blockers while preserving 100% of `v2.2`'s formal soundness invariants:

1. **Fix `qualify_stress()` (`run_overnight_v2.py`)**:
   - Explicitly require `action_tag = "ATTEMPT"` and include diagnostic details (`tag`, `has_eq`, `bad_eqs`, `alg_match`, `text_head`) in the failure message; harden the algebra regex against paired Markdown `*`/`**`, possessives (`Zoë's`), and English hyphens (`T-chart`, `2-D`).
2. **Decouple Student prose from formal arithmetic (choose one before Wave 4)**:
   - **Option (i) — Structured Student JSON (zero model change, 100% formally sound)**: Extend Student JSON to `{"text": "...", "equations": ["15 * 3 = 45", ...], "action_tag": "..."}` (or require verbatim alignment of each bare numeric equation in `equations` against `text` / verify `equations` directly with `math_verifier.py` while keeping `text` checked for conflicts/unfinished/algebra). This eliminates the prose-wrapper vs soundness trade-off completely.
   - **Option (ii) — Alternative Student Model Test (zero schema change)**: Run a 10-minute Wave 1 probe with a stronger instruction-following student (e.g., `Qwen3.5-4B` or `gemma-4-E4B-it`) under pristine `v2.2` `STUDENT_SYSTEM_PROMPT` to check whether native `parse_rate >= 70%` is achieved without changing Student JSON.
3. **Deterministic Span Derivation for Unique Verbatim Quotes (`schemas.py` / `run_overnight_v2.py`) + `_completed_work` / Unit Fixes**:
   - When `claim["quote"]` occurs **exactly once** verbatim in `latest_student` / `latest_tutor`, derive `[start, end]` deterministically (requiring model-supplied `span` only when `text.count(quote) > 1`). This directly removes `OFFSET_OUT_OF_BOUNDS` and `AMBIGUOUS_QUOTE` without wasting `ATTEMPT_1` retries or weakening verbatim grounding.
   - Fold in our `431`-test-verified `_completed_work` fixes (explicit `* 1` verb pivots when nontrivial work exists elsewhere; exact chained & direction-verified 2-step verb pivots) and exact-value-gated `unknown` handling for `"1 cup = 8 oz"` / `"42 pizzas * 0.5kg = 21kg"`.
