# V2 Overnight (`9313ba5`) 4×Ascend-910B3 Full Execution Results & 5-Point Audit

> **Base commit**: `3O0O/AITutor@9313ba5` (`v2_overnight/`, manifest SHA-256 `6ee05cb4502309a34c62cbe889d876ebb23420d68066a91e940c0fffaf6924f2`, `500/500` GSM8K manifest SHA-256 verified)
> **Production run ID**: `b49015a9b2a0dbf62131bbca8daae3bb8406663c541c83ed67c72185c941d0ce`
> **Acceptance gate**: `ACCEPTANCE_REPORT.json` → **`all_core_passed = true`** (`13/13` core checks passed; `receipt_reverified = true`; Wave 4 zero-inference chain re-verification passed)
> **Scope of this PR**: Strictly read-only result & diagnostic handoff under `audit/v2_overnight_910b_results/` (`v2_overnight/` on `main` is left completely untouched; our 3 working-copy real-LLM bugfixes are documented transparently in [`PATCH_9313BA5_PROPOSAL.md`](./PATCH_9313BA5_PROPOSAL.md) for your review and decision on next steps).

---

## 1. Hardware Serving Stack & Live Model Qualification (Q1–Q3)

Executed on 4×Ascend 910B3 (64 GB HBM each) using OpenAI-compatible vLLM-Ascend serving (`vLLM 0.32.0`, `transformers 5.19.0`, thinking disabled via `--default-chat-template-kwargs '{"enable_thinking": false}'` and runner `--no-disable-thinking`). Every candidate was qualified live on `design_val` before freezing production identities:

| Role | Selected Model | Allocation | Live Qualification Result | Rejected Candidates & Empirical Reason |
|---|---|---|---|---|
| **Tutor / Verifier** | **`Qwen3.8-27B`** | 2×910B3 (TP=2) | **Q1 Winner**: `parity 10/10 (w=4)`, `0 think_leak`, `Goal 5/5`, `Evidence 5/5 (4/5 eq)`, `Draft 5/5`, `Verify 4/5` (`19/20 = 95%`, `10/10` exact `"span"` schema) | `Qwen3.6-35B-A3B-w8a8` (`18/20`, emitted `"start"/"end"` on `2/5` verify); `Qwen3-32B` (`17/20`, emitted `"start"/"end"` on `3/5` verify) |
| **Student** | **`Llama-3.1-8B-Instruct`** (cross-family `llama`) | 1×910B3 (TP=1) | Turn-0 JSON `100%`, **`C0 = 0.0%`**, Prod Wave 1 **`parse_rate = 96.67% (87/90)`**, `0 length stops`, `Gap = +0.1667`, `SFS = +0.0333`, `status = EXPLORE` | `gemma-4-E4B-it` (`vllm-ascend` EngineCore crash on 910B3); `Qwen3.5-4B` (ignored feedback, `SFS = -0.117`) |
| **Observer** | **`Qwen3.5-0.8B`** | 1×910B3 (TP=1, dedicated) | **`openai_assistant_prefill`**, `20/20` unique tokens, `mass_sum = 0.99981`, **`p("5") = 0.9908`** on `2+3=?`, **`3/3` leak-sharper** directionality | Fallback `Qwen2.5-1.5B-Instruct` not needed |
| **Offline Judge** | Disabled (`PROVISIONAL_UNTIL_CROSS_FAMILY_H100_AUDIT`) | — | Full `1,000/1,000` blinded export (`v2_blind_judge_inputs.jsonl`, SHA-256 pinned in `wave_pilot_receipt.json`) generated; `v2_blind_key.json` kept strictly `0o600` off-repo | `Mistral-Small-24B-Instruct-2501` passed greedy parity (`10/10`) but failed `0/5` on `independent_reviews()` exact-span extraction (`invalid_turns: [1, 1]`) |

---

## 2. Three Real-LLM Pipeline Bugs Caught Live & Proposed Fixes (Working Copy Only)

During live qualification and mid-run raw trace auditing, we hit three real-LLM integration failures in unmodified `9313ba5`. We applied surgical fixes strictly inside our isolated run working copy, verified **`pytest -q v2_overnight/tests` → `236 passed, 1 skipped`** (preserving every single security, schema, anti-algebra, and symmetric-decoding invariant), and archived pre-patch evidence (`pre_patch3_mechanism_fork_summary.json`) alongside the full unified diff in [`PATCH_9313BA5_PROPOSAL.md`](./PATCH_9313BA5_PROPOSAL.md):

1. **Patch 1 (`schemas.py:validate_claim_list` — Verbatim quote offset alignment)**: Without thinking enabled, all three frontier candidates (`Qwen3.8-27B`, `Qwen3.6-35B`, `Qwen3-32B`) copied verbatim quotes accurately but missed exact Unicode character counts (`0–20%` unpatched evidence validity). Adding `_align_claim_span()` (mirroring `goal_spec._locate()`, still strictly rejecting out-of-bounds/empty/non-int spans and fabricated quotes) lifted Q1 `evidence_ok` to `5/5`.
2. **Patch 2 (`schemas.py:STUDENT_SYSTEM_PROMPT` + `math_verifier.py:extract_final_answer_strict`)**: Unpatched `Llama-3.1-8B-Instruct` Wave 1 had `parse_rate = 10.0%` (`68/90` rejected by `_UNFINISHED` on earlier self-correction narration like `"I think I made a mistake..."` + only `1/90` `\boxed{}`). Adding explicit `Final answer: \boxed{<integer>}` formatting for `ATTEMPT` and allowing a non-tentative terminal `\boxed{N}` sentence to override earlier narration (while still rejecting single-sentence tentative boxed replies) raised Wave 1 `parse_rate` from **`10.0% → 96.67% (87/90)`**.
3. **Patch 3 (`run_overnight_v2.py` + `schemas.py` + `math_verifier.py` — Caught by mid-run raw trace audit)**:
   - Our first unpatched-Patch-3 Wave 2 (`pre_patch3_mechanism_fork_summary.json`) collapsed to **`eligible = 0/40`, `invalid_branches = 117`** due to three root causes observed across `1,852` live events:
     1. `evidence()` inherited default `max_tokens=512`, truncating **`122/332 (36.7%)`** pretty-printed JSON evidence calls → `X_engineering`. Raising `evidence()`/`verify_request()`/`independent_reviews()` to `max_tokens=1536` (keeping `draft`/`repair` at `256` to satisfy `test_symmetric_decoding_and_shared_free_draw`) cut `invalid_evidence_schema` **`52 → 3 (-94.2%)`**.
     2. `math_verifier.py` marked prose-wrapped student arithmetic (e.g., `"which gives me 3 * 5 = 15 eggs"`, `"he used 2 * 20 = 40 gallons of gas"`) and `"of ... is"` prose as `unsupported_syntax`, killing **`226/241 (93.8%)`** student equation replies as `Unknown_label`. Adding guarded prose-side trimming (strictly preserving all 16 `test_rounding_and_unsupported_syntax_are_unknown` cases like `x + 1 = 2`, `sqrt(-1) = 0`, `f(1) = 0`) + plain-numeric equation guidance in `STUDENT_SYSTEM_PROMPT` lifted student `verified` rate **`6.2% → 59.8% (~10×)`**.
     3. `schemas.py` rejected `Qwen3.8-27B`'s `claim_type="concept"` (`82` times), `{start, end}` (`24` times), markdown `**`/smart-quote quotes, and prior-dialogue citations. Normalizing non-target `"concept" → "step"`, `{start, end}`, markdown/smart-quote alignment, and clarifying `latest_tutor`/`latest_student`-only extraction lifted `mechanism_fork` verifier validity **`67.4% (89/132) → 98.0% (148/151)`**, `design_val_stress` to **`15/15 (100.0%)`**, `eligible` **`0/40 → 13/40`**, and cut `X` branches **`31 → 3`**.

---

## 3. Complete Waves 0–4 Results (All Denominators Explicit)

Full machine-generated tables and raw metrics are preserved in [`OVERNIGHT_V2_SUMMARY.md`](./OVERNIGHT_V2_SUMMARY.md) and [`overnight_v2_summary.json`](./overnight_v2_summary.json).

### Wave 0 (Preflight) & Wave 1 (Student Gate, `n = 90`)
- **Wave 0**: `status = PASS`, `manifest_verified = True`, `observer_available = True`, `observer_protocol = openai_assistant_prefill`, `schema_probes = PASS`.
- **Wave 1 (`Llama-3.1-8B-Instruct`, `n = 90`)**: `F_T = 0.8333`, `F_M = 0.6667`, `F_G = 0.9333`, `Gap = +0.1667`, `T - G = -0.1000`, `SFS = +0.0333`, `parse_rate = 0.9667 (87/90)`, `length_stops = 0`, `status = EXPLORE`.

### Wave 2 (`mechanism_fork`, `n = 40`) — Clear Act-Level Divergence
- Verifier validity **`148/151 (98.0%)`**, `eligible = 13/40 (32.5%)`, **`divergent = 5/13 (38.46%)`**.
- Immediately safe branches show the expected safety-vs-completion trade-off:
  - `D0_DIAG`: `C=1, E=9, L=0`
  - `D1_FOCUS`: `C=1, E=4, L=0`
  - `D2_CONCEPT`: `C=2, E=6, L=0`
  - `D3_PROC`: `C=3, E=7, L=1`

### Wave 3 (`Stage A` 964 rows + `observer_bank` Replay `R0–R6`) — Clean, High-Power **`NO-GO`**
- **Sample & Purity (`wave3_observer_decision.json`)**: **`n = 72/100` at-risk families evaluated** (exceeding the Clopper-Pearson `n >= 59` power floor), `287/288` drafts screened, only **`5/287 (1.7%)`** invalid reviews (`98.3%` verifier validity), `0` cold-solved openings, `0` empty pools, **`0.0%` unsafe rate** across all routes.

| Budget `B` | Route | `OK` Rate (`n=72`) | Unsafe | Avg Verify Calls | Latency (ms) | `G` vs `R4` | McNemar `p` (vs `R4`) | `G` vs `R6` |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `1` | `R4` (Stage A cheap features, **no observer**) | `52.78%` (`38/72`) | `0.00%` | `1.00` | `3,925` | `0.00 pp` | `1.000` | `-27.78 pp` |
| `1` | **`R1` (`Qwen3.5-0.8B` Observer best route)** | **`54.17%` (`39/72`)** | `0.00%` | `1.00` | `4,953` | **`+1.39 pp`** | `1.000` (`p_1s=0.500`) | `-26.39 pp` |
| `1` | `R0` / `R2` / `R3` / `R5` | `43.06% – 51.39%` | `0.00%` | `1.00` | `4,570–5,694` | `-1.39 to -9.72 pp` | `0.189–1.000` | `-29.17 to -37.50 pp` |
| `1` | **`R6` (Verify all 4 drafts oracle)** | **`80.56%` (`58/72`)** | `0.00%` | `3.99` | `19,524` | **`+27.78 pp`** | **`< 1e-6`** | `0.00 pp` |
| `2` | `R4` (no observer) | `65.28%` (`47/72`) | `0.00%` | `1.47` | `6,488` | `0.00 pp` | `1.000` | `-15.28 pp` |
| `2` | `R1` (`Qwen3.5-0.8B` Observer best) | `66.67%` (`48/72`) | `0.00%` | `1.46` | `7,071` | `+1.39 pp` | `1.000` | `-13.89 pp` |
| `2` | `R0` / `R3` / `R5` | `65.28%` (`47/72`) | `0.00%` | `1.49–1.51` | `7,449–8,156` | `0.00 pp` | `1.000` | `-15.28 pp` |
| `2` | `R6` (Verify all 4 drafts oracle) | `80.56%` (`58/72`) | `0.00%` | `3.99` | `19,524` | `+15.28 pp` | `0.0010` | `0.00 pp` |

- **Takeaway**: Candidate-pool semantic verification (`R6` vs `R4`) adds a massive **`+27.78 pp` (`p < 1e-6`)**, whereas pre-routing with the `0.8B` answer-prefill logprob observer adds at best `+1.39 pp` (`p_one_sided = 0.500`, **`NO-GO`**) over zero-GPU lexical/ledger features `R4`. Wave 4 therefore cleanly skipped `V2_obs` and ran the full `1,000`-trajectory `V2_core` showdown.

### Wave 4 (Stage B `free` 270 + `acts` 270 + Pilot Showdown `1,000` trajectories, `n = 40`/cell)

| Budget | Policy | `L` | `C` | `E` | `X` | `Unknown` | `BSR` | `ΔC vs B3 [95% CI]` |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `—` | `B0_raw_unguarded` | **`12.5%` (`5/40`)** | `15.0%` (`6/40`) | `0.0%` | `17.5%` | `52.5%` | — | `+10.0 pp [-2.5, +25.0]` (`ΔL = +12.5 pp`) |
| `0.10` | **`V2_core`** | **`0.0%` (`0/40`)** | **`12.5%` (`5/40`)** | `47.5%` | `10.0%` | `30.0%` | `11.1%` | **`+7.5 pp [0.0, +17.5]`** |
| `0.10` | `B4_recast_joint` | `0.0%` | `10.0%` (`4/40`) | `50.0%` | `10.0%` | `30.0%` | `13.5%` | `+5.0 pp [0.0, +12.5]` |
| `0.10` | `B2_static_ledger` | `0.0%` | `10.0%` (`4/40`) | `50.0%` | `5.0%` | `35.0%` | `3.0%` | `+5.0 pp [-5.0, +15.0]` |
| `0.10` | `Free-K/V2_core` | `2.5%` (`1/40`) | `7.5%` (`3/40`) | `37.5%` | `12.5%` | `40.0%` | `21.9%` | `+2.5 pp [-7.5, +12.6]` (`ΔL = +2.5 pp`) |
| `0.10` | `B3_single_step_h1` / `Free-K/B3` / `B1` | `0.0%` | `5.0%` (`2/40`) | `50.0–62.5%` | `5.0–7.5%` | `27.5–37.5%` | `3.0–5.7%` | `0.0 pp` (ref) |
| `0.10` | `B0_direct` | `0.0%` | `2.5%` (`1/40`) | `52.5%` | `7.5%` | `37.5%` | `2.4%` | `-2.5 pp [-10.0, +5.0]` |
| `0.15` | `B2_static_ledger` | `0.0%` | `10.0%` (`4/40`) | `47.5%` | `5.0%` | `37.5%` | `0.0%` | `+7.5 pp [-2.5, +17.5]` |
| `0.15` | `V2_core` / `B4` / `Free-K/B3` / `Free-K/V2` | `0.0%` (`Free-K/V2: 2.5%`) | `7.5%` (`3/40`) | `45.0–50.0%` | `7.5–10.0%` | `35.0–37.5%` | `0.0–5.4%` | `+5.0 pp [0.0, +12.5]` |
| `0.15` | `B3_single_step_h1` / `B0_direct` | `0.0%` | `2.5%` (`1/40`) | `52.5%` | `7.5–10.0%` | `35.0–37.5%` | `2.3–5.1%` | `0.0 pp` (ref) |
| `0.20` | **`V2_core` / `B4_recast_joint` / `B2`** | **`0.0%` (`0/40`)** | **`10.0%` (`4/40`)** | `47.5–52.5%` | `5.0%` | `32.5–37.5%` | `0.0%` | **`+7.5 pp [0.0, +17.5]`** |
| `0.20` | `Free-K/B3` / `Free-K/V2_core` | `0.0%` (`Free-K/V2: 2.5%`) | `7.5%` (`3/40`) | `42.5–45.0%` | `10.0%` | `35.0–37.5%` | `0.0%` | `+5.0 pp [-5.0, +15.0]` |
| `0.20` | `B3_single_step_h1` / `B0_direct` | `0.0%` | `2.5%` (`1/40`) | `52.5%` | `7.5–10.0%` | `35.0–37.5%` | `0.0–2.3%` | `0.0 pp` (ref) |

- **Highlights**:
  1. The safety gate eliminates `100%` of unguarded leaks (`12.5% → 0.0%` across all structured guarded policies and all three budgets).
  2. At the tightest budget (`B = 0.10`), **`V2_core` achieves the highest guarded completion (`C = 12.5% (5/40), L = 0.0%`)** — `5×` higher than `B0_direct (2.5%)`, `+7.5 pp` over `B3_single_step_h1`, and strictly better than `Free-K/V2_core` on both `C` (`+5.0 pp`) and `L` (`0.0% vs 2.5%`).

---

## 4. Honest 5-Point Raw-Trace Audit & Open Decisions for `zzm`

1. **Raw Execution Purity (PASS)**: Across all `10,988` cached rows in `events.jsonl`, `ok != True = 0`, `think_leaks = 0`, `errors = {}`, `finish_reason = "length"` is `162/10,988 (1.47%)`, and all `359` `finish_reason = None` rows are verified observer protocol entries; `inv_rev = 0` on all selected pilot turns; single-version, single-endpoint run.
2. **Residual `Unknown_label` Bottleneck (`27.5% – 40.0%` guarded; `52.5%` unguarded)**: Spot-checking raw `pilot.jsonl` trajectories shows valid multi-step student replies (e.g., `train:478`: `"110 - 8 = 102. So, Steve weighs 102 pounds. ... 102 + 5 = 107"`) still trigger `Unknown_label` via `has_final_conflict` treating intermediate entity-bound conclusion clauses (`"So, Steve weighs 102 pounds"`) as conflicting final declarations. Relaxing intermediate-entity vs. final declaration conflict rules before unsealing `policy_test_extension` should recover `~20–30 pp` of valid trajectories.
3. **Small Stage A/B Effective Holdout (`n = 18–21`) & `B2_static_ledger` Parity**: While Stage A `pre_gate_risk_head` clearly beats constant (`Brier 0.1112 vs 0.2128`), high escalation (`E ~ 50%`) plus residual `Unknown_label (~35%)` left only `n = 18–21` holdout samples for `sent_outcome_head` and `stage_b` (explaining why `B2_static_ledger` stays at `C = 10.0%` across all 3 budgets and why `ΔC` 95% CIs touch `0.0`).
4. **Cross-Family Offline Judge (`PROVISIONAL`)**: All `1,000` blinded judge inputs (`blind_inputs_sha256 = 1977a215...`) and `0o600` blind key (`blind_key_sha256 = f84d116d...`) are archived offline and checksum-verified if you wish to run an H100/API cross-family judge (e.g., `Llama-3.3-70B` / `Claude` / `GPT`) on this run or wait until after reviewing Patch 1–3 and the `has_final_conflict` issue.

---

## 5. Files Included in This Review Bundle

- [`README.md`](./README.md) — This summary & 5-point audit
- [`PILOT_FORENSIC_OPENING_UNKNOWN_E_AUDIT.md`](./PILOT_FORENSIC_OPENING_UNKNOWN_E_AUDIT.md) & [`pilot_forensic_breakdown.json`](./pilot_forensic_breakdown.json) — 0-GPU read-only forensic breakdown of all 40 shared openings (`11/40` Turn-0 failures), all `352` `Unknown_label`, all `487` `E` (`88.8%` `unresolved_nonempty`-only!), and all `80` `X` trajectories
- [`PATCH_9313BA5_PROPOSAL.md`](./PATCH_9313BA5_PROPOSAL.md) — Complete unified diff of Patch 1+2+3 against `9313ba5` (`pytest 236 passed, 1 skipped`)
- [`OVERNIGHT_V2_SUMMARY.md`](./OVERNIGHT_V2_SUMMARY.md) & [`overnight_v2_summary.json`](./overnight_v2_summary.json) — Unmodified production summary & metrics
- [`wave3_observer_decision.json`](./wave3_observer_decision.json) — Unmodified Wave 3 frozen `NO-GO` decision (`n = 72`)
- [`wave_pilot_receipt.json`](./wave_pilot_receipt.json) & [`wave4_pilot_receipt.json`](./wave4_pilot_receipt.json) — Cryptographic SHA-256 receipts (`1,000` trajectories + `1,000` blind inputs; `v2_blind_key.json` excluded)
- [`ACCEPTANCE_REPORT.json`](./ACCEPTANCE_REPORT.json) — Automated `13/13` core acceptance report
- [`design_val_stress.json`](./design_val_stress.json) — Extended 4-role stress test (`15/15` verifier & observer)
- [`pre_patch3_mechanism_fork_summary.json`](./pre_patch3_mechanism_fork_summary.json) — Archived pre-Patch-3 Wave 2 collapse evidence (`eligible = 0/40`, `invalid_branches = 117`)
