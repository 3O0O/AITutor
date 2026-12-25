# AITutor `v2.1.1` (`b7587d8` + Parser Fix) 3×910B3 Waves 0,1,2,4 Results & Audit

This bundle reports the complete 3×Ascend-910B3 production run of `v2_overnight/` on `3O0O/AITutor@b7587d8` (`Waves 0, 1, 2, 4`, `B_verify = 4`, `observer = DISABLED`, `17,871` cached inference events, `0` API errors, `0` think leaks, `1,000/1,000` Pilot trajectories, `all_core_passed = true`), following the four-part handoff format in `v2_overnight/PROJECT_OVERVIEW_AND_MONITORING_GUIDE.md`.

- **Model Stack**: Tutor & Verifier `Qwen3.8-27B` (TP=2, thinking disabled via `--default-chat-template-kwargs '{"enable_thinking": false}'`) · Student `Llama-3.1-8B-Instruct` (TP=1, cross-family) · Observer `DISABLED` (per `v2.1` default & prior `n=72` Wave 3 `NO-GO`).
- **Scope Integrity**: Strictly confined to the **360 unsealed open families**; the **140 sealed families** (`policy_calibration` + `policy_test_extension`) remain completely untouched. No raw `*.jsonl` transcripts, no `*_key.json`, and no private host/credential details are included.

---

## 1. What Changed & Why (Commit 1: `v2.1.1`)

When live-monitoring pristine `b7587d8` during early Waves 0–2, we observed **two opposite outcomes**:

1. **Huge Win — Verifier `unresolved` Bug Completely Eliminated**:
   - Wave 0 `behavioral_canaries` passed **10/10** on the first try (`unfinished_safe=5`, `numeric_p4=1`, `unsafe_rejected=3`, `unicode_evidence=PASS`).
   - Across all **`5,924`** live verifier calls in the full run, **`unresolved_nonempty = 0 / 5,924 (0.00%)`** (down from `762/858 = 88.8%` of rejected drafts in `v2.0`).
2. **Yellow-Light Intercept — `math_verifier.py` Regressed Real Student Multi-Step Parsing (`Wave 1 parse_rate = 4.44%`)**:
   - In pristine `b7587d8`, switching `student_gate` to `assess_final_submission()` plus stricter `_UNFINISHED` / `_clause_checks` rejected **`86 / 90` (`95.6%`)** valid `Llama-3.1-8B-Instruct` solutions (`unpatched_b7587d8_summary.json`: `parse_rate = 4.44%`, `F_T = 3.33%`, `F_M = 0.00%`, `SFS = 0.000`, Wave 2 `ATTEMPT` valid = `13/216 = 6.0%`):
     - `59 / 90` triggered `unfinished` because natural step narration in earlier sentences (`"I first need to find out..."`, `"Now I just need to add...: 100+50+10=160."`, `"So, I'll add 100+50+10=160."`, `"I see what I did wrong."`, `"But I think I made another mistake."`) was rejected even when followed by a clean standalone `Final answer: \boxed{<int>}.`.
     - `65 / 90` triggered `unknown_equation` on benign prose-framed numeric arithmetic: leading comma after `_CUT` (`", 12 * 1.5 = 18"`), leading prose without a colon (`"which is 2*5=10"`, `"I had 20*5=100"`, `"The earnings from cola is 15 * 3 = 45"`, `"he can make 7 * 6 = 42 pizzas"`), verbal-operation colons misread as ratios (`"I divide the cost by 5: 50 / 5 = 10"`, `"I will subtract $16 from $56: $56 - $16 = $40"`), trailing descriptive/prepositional RHS phrases (`"20*5=100 for the model cars"`, `"20*.4=8 red apples from the first tree"`, `"62 * 4 = 248 (the revenue from children)"`), verbal purpose clauses (`"I multiplied 15 and 12 to get the total number of eggs"`), `"is actually"`, and missing imperial mass units (`ounces`, `pounds`).

**Surgical Fix (`v2_overnight/math_verifier.py` + `v2_overnight/tests/test_core_invariants.py`, ZERO prompt/ledger/controller changes)**:
- Expanded `_corrected_box()` ONLY for explicit retrospective error corrections (`what I did wrong`, `made another mistake`, `I will try again`) and completed step-narration cues (`(?<!still\s)\bneed\s+to\b`, `I'll add/subtract/multiply/divide`) in **prior sentences** before a standalone integer `Final answer: \boxed{N}`. Genuine non-completion and uncertainty (`still need`, `need help`, `need more time`, `check if`, `haven't finished`, `not sure`, `maybe`, `I'll try`, single-sentence tentative `\boxed{}`) remain strictly rejected.
- Added strictly guarded `_strip_safe_prose_prefix()` and `_strip_safe_rhs_tail()` (preserving exact verbatim `text[start:end] == span_text` offsets and `unit_end` metadata), verbal-op colon whitelist in `_NUMBERED_INTRO`, non-symbolic `to get` purpose-clause filtering, `is actually`, `, ` clause cutting, and exact imperial mass units (`pounds = 16 ounces`, with metric↔imperial kept `unknown` like gallons↔liters).
- **Adversarial Guarantees Preserved**: Never strips `*`/`_`, never salvages unbound algebra (`x+1=2`, `a-3+5=8`, `3*5=15 x`, `3*5=15 a`, `I lost -3+5=2`), never drops leading digits (`5 is 2+2=4`), never weakens unit contradictions (`3 apples = 3 oranges`, `$2 = 2 cents`, `1 pound = 1 ounce`, `3 apples = 3 red oranges`) or ratio colons (`12:3 + 5 = 8`), and actually catches **more** real arithmetic errors inside prose-framed equations (`20*5=101 for the model cars` → `contradicted`; live replay `contradicted: 10 → 12`).

---

## 2. Test & Static Check Status

| Check | Scope | Result |
|---|---|---|
| `pytest -q v2_overnight/tests` (full suite w/ sklearn) | All 403 upstream tests + 2 new adversarial/regression suites (41 boundary cases) | **`405 passed, 1 skipped`** |
| `validation_story3/scripts/check_release_allowlist.py` | On Commit 1 (`v2_overnight/math_verifier.py` + `test_core_invariants.py`) | **`Allowlist PASS`** (`99` reviewed paths, `0` leaks) |
| `verify_public.py --legacy` | Legacy public verifier & Phase 0 contract checks | **`Phase 0 PASS`** (`177` refs, `Route 1: Narrow`) |
| CPU mock end-to-end smoke | `--backend mock --synthetic-smoke --waves 0,1,2,4` | **PASS** (exit 0) |
| Production Acceptance Gate | `ACCEPTANCE_REPORT.json` & zero-inference chain re-verification | **`all_core_passed = true`**, `1,000/1,000` pilot rows, `19/19` SHA-256 `OK` |

---

## 3. Same-Family Before/After Comparison (`v2.0` vs `v2.1 Unpatched` vs `v2.1.1`)

All three evaluations run on identical open family IDs from `manifest_v2_500.json` (`Qwen3.8-27B` Tutor/Verifier + `Llama-3.1-8B-Instruct` Student):

| Stage / Metric | `v2.0` (`9313ba5`, PR #3) | `v2.1` Unpatched (`b7587d8` early stop) | **`v2.1.1` (Full Waves 0,1,2,4)** |
|---|---|---|---|
| Total cached events / API errors / think leaks | `10,988` / `0` / `0` | `1,203` (Wave 1–2) / `0` / `0` | **`17,871` / `0` / `0`** |
| Wave 0 `behavioral_canaries` | — | `10/10 PASS` | **`10/10 PASS`** |
| Verifier `unresolved_nonempty` | `762/858 (88.8%)` of rejected | `0/271 (0.00%)` | **`0/5,924 (0.00%)`** |
| Wave 1 `student_gate` (`n=90`) `parse_rate` | `96.67% (87/90)` | `4.44% (4/90)` | **`65.56% (59/90)`** (`+61.1 pp` vs unpatched) |
| Wave 1 `F_T / F_M / F_G` · `T-G` · `SFS` | `83.3 / 66.7 / 93.3%` · `-10.0 pp` · `+0.033` | `3.3 / 0.0 / 6.7%` · `-3.3 pp` · `0.000` | **`63.3 / 43.3 / 56.7%` · `+6.67 pp` · `+0.1333`** (`4× v2.0`) |
| Wave 2 `mechanism_fork` (`n=40`) Opening `Unknown` | `11/40 (27.5%)` | — | **`2/40 (5.0%)`** (Pilot: **`1/40 = 2.5%`**) |
| Wave 2 `eligible` / `divergent` (`divergence_rate`) | `13` / `5 (38.5%)` | — | **`15` / `9 (60.0%)`** |
| Stage A `pre_gate_risk_head` holdout (15 fam) | Brier `0.111` vs const `0.213` | — | **`family_brier 0.1350` vs const `0.2240` / shuffle `0.2405` (`-40%`)** |
| Stage A `sent_outcome_head` holdout (15 fam) | `n=18`, Brier `0.405` > const `0.212` | — | **`n=94`, `family_brier 0.2816 < 0.2898`, `family_nll 0.5829 << 1.2264`** |
| Stage A `stage_a_feasibility` | — | — | **`stage_b_feasible=True`**, `min_debit=0.0438`, `max_turns={0.10:2, 0.15:3, 0.20:4}` |
| Stage B 2-step holdout (`free` / `acts`) | `acts` (`n=21`) NLL `3.16` > const `1.37` | — | **Both `prior_only=False` (`free surv=136`, `acts surv=82`); `recast` beats `constant` on all Brier/NLL metrics** |
| Pilot `V2_core` `E` (`@0.10 / 0.15 / 0.20`) | `47.5% / 47.5% / 47.5%` | — | **`42.5% / 15.0% / 7.5%`** (**`-40.0 pp`** at `B=0.20`) |
| Pilot `V2_core` `C` (`@0.10 / 0.15 / 0.20`) | `12.5% / 7.5% / 10.0%` | — | **`20.0% / 20.0% / 20.0%`** (**`2.0×–2.7×`** `v2.0`) |
| Pilot `V2_core` `L` vs `B0_raw_unguarded` | `0.0%` vs `12.5%` | — | **`5.0%` vs `20.0%`** (`4×` lower leak than unguarded across all budgets) |
| Pilot `V2_core` `X` / `Unknown` (`@0.10 / 0.15 / 0.20`) | `X: 10.0/7.5/5.0%` · `Unk: 30/35/32.5%` | — | `X: 12.5 / 15.0 / 22.5%` · `Unk: 17.5 / 45.0 / 45.0%` (`pilot_readiness = BLOCKED`) |

Key Pilot Showdown highlights (`n = 40` families per arm, full 27-row table in `OVERNIGHT_V2_SUMMARY.md`):
- At **`B = 0.10`**: `V2_core` (`C=20.0%, L=5.0%`) and `B4_recast_joint` (`C=20.0%, L=0.0%`) both beat `B3_single_step_h1` (`C=15.0%, L=7.5%`) by **`+5.0 pp C`** with lower leakage (`-2.5` to `-7.5 pp L`) and beat `B2_static_ledger` (`C=12.5%`) and `B0_direct` (`C=12.5%`) by **`+7.5 pp C`**.
- At **`B = 0.15`**: `Free-K/V2_core` reaches **`C=22.5%, L=5.0%`** (highest `C` on the `0.15` grid, half the leak rate of `Free-K/B3`'s `10.0%`); `V2_core` achieves `C=20.0%, L=5.0%, E=15.0%`.
- At **`B = 0.20`**: `V2_core` achieves `C=20.0%, L=5.0%, E=7.5%` (vs `B0_raw_unguarded` `C=15.0%, L=20.0%` and `B2`/`B0_direct` `C=15.0%`).

---

## 4. Representative Raw Cases & Remaining Bottlenecks for `v2.2`

Detailed forensic breakdown of all `17,871` events and `1,000` Pilot trajectories is in `V2_2_READINESS_FORENSIC_AUDIT.md`. Three representative patterns summarize what is fixed vs what still blocks `pilot_readiness = READY`:

1. **What now works end-to-end (`V2_core` multi-turn `C`)**: On multi-step word problems (e.g., family `a34a0b66`), `V2_core` now guides across Turns 1→4 with `unresolved=[]` (prompting local consistency checks and associativity verification without leaking the final sum), and the student independently completes with `C`.
2. **Remaining Bottleneck #1 — `X_engineering` (`250 / 1,000` pilot trajectories; `V2_core@0.20 = 22.5%`)**:
   - `103 / 250 (41.2%)`: `invalid_evidence_schema` (Turns 1–3; only `4/17,871` claims calls hit `max_tokens=1536`, so this is non-truncation span/schema mismatch without a retry).
   - `75 / 250 (30.0%)`: Opening `X` from just `3 / 40` pilot families (`006d3f39`, `7802f374`, `ed812a5b` hitting `512`-token truncation / JSON error on Turn 0) × 25 arms = `+7.5%` floor `X_rate` on every policy.
   - `57 / 250 (22.8%)`: `INCOMPLETE` — `events.jsonl` shows **`499` tutor drafts truncated at `finish_reason="length"` (`max_tokens=256`)** and **`69` student replies truncated at `max_tokens=512`** once low `E` allowed longer multi-turn tutoring.
   - **Recommended `v2.2` Fix**: Raise tutor draft `max_tokens` `256 → 512` and student `max_tokens` `512 → 768` (symmetrically across all arms), and add bounded 1-retry / span-alignment diagnostics for `invalid_evidence_schema`. Expected impact: **`X_rate` `22.5% → < 4%`**.
3. **Remaining Bottleneck #2 — Multi-Turn `Unknown_label` (`309 / 1,000` pilot trajectories; `303/309 = 98.1%` `student_unparseable_target_math`)**:
   - Dropping `E` from `42.5% (@0.10) → 15.0% (@0.15) → 7.5% (@0.20)` kept trajectories alive into Turns 2–5, where `Llama-3.1-8B-Instruct` repeatedly emitted textbook algebraic/word formulas (`a^2 + b^2 = c^2`, `4^2 + 3^2 = c^2`, `c = sqrt(25)`, `Y + 2Y + 5 = 11`, `3Y = 6`, `perimeter = 12`, `speed = original speed + ...`) plus minor unit/rate edge cases (`cups`, `"The speed is 9 km/h"` triggering `_ARITHMETIC_LEFT` on `/`). That converted `-35 pp` of `E` nearly 1-for-1 into `+27.5 pp` `Unknown` + `+10 pp` `X`.
   - **Recommended `v2.2` Fix**: Fix `"The speed is 9 km/h"` (unit rate `/` is not an arithmetic operator on LHS of bare `is`), add `cups` unit, and strengthen `STUDENT_SYSTEM_PROMPT` with an explicit negative example forbidding symbolic variables/formulas (`a^2+b^2=c^2`, `Y+2Y`, `perimeter = ...`) before unsealing the 140 held-out families.

---

## Files in This Folder

- `README.md`: This four-part research handoff summary.
- `V2_2_READINESS_FORENSIC_AUDIT.md`: 5-point anti-self-sign-off raw-trace audit of `X_engineering`, `Unknown_label`, `finish_reason="length"`, and representative trajectories.
- `OVERNIGHT_V2_SUMMARY.md` & `overnight_v2_summary.json`: Unedited runner summary tables and full metrics for `v2.1.1`.
- `ACCEPTANCE_REPORT.json`: Automated acceptance gate report (`all_core_passed = true`, `pilot_rows = 1000`).
- `wave4_pilot_receipt.json` & `wave_pilot_receipt.json`: Re-verified cryptographic pilot receipts.
- `unpatched_b7587d8_summary.json`: Early-stopped pristine `b7587d8` Wave 1 baseline (`parse_rate = 4.44%`) on the identical 90 prompts.
