# Concrete Structural Fix Proposal (`v2.2.2` / `v2.3`) Before Launching Full Wave 4

Based on our live 3×910B3 Stage 1 run (`40` `stage_b_train` families, `153` trajectories, `2,071` events), below are the 3 targeted structural upgrades that address **`>80%` of live `X` and `Unknown`** without weakening safety soundness or overfitting to individual GSM8K splits.

---

## Fix 1: Eliminate `AMBIGUOUS_QUOTE` & Break the `ATTEMPT_1` Retry Deadlock (`~68%` of Live `X`)

**Observed failure**: `110/176 (62.5%)` ambiguous quotes are `<= 12` chars (`66/176` bare numbers like `"72"`/`"120"`), `Qwen3.8-27B` char-offset error is `p50 = 112` chars (`<= 16` chars in only `11/176 = 6.25%`), and `ATTEMPT_1` succeeded only `1/58 (1.72%)` times (`44` repeated `AMBIGUOUS_QUOTE`, `9` `protected_claim_changed_or_missing`).

**Zero-soundness-loss fix (`schemas.py` + `run_overnight_v2.py`)**:
1. **Unique-clause quoting rule in `_CLAIM_RULES`**: Explicitly instruct the verifier:
   > *"Copy a verbatim equation or full clause (never a bare number or short repeated expression) long enough to occur ONCE in the latest message."*
   When `quote` occurs uniquely once, `_model_alignment()` already recovers exact Unicode `[start, end]` deterministically with zero offset counting.
2. **Targeted `AMBIGUOUS_QUOTE` retry instruction (`build_schema_retry_instruction`)**: Instruct `ATTEMPT_1` to **expand each repeated quote with surrounding verbatim words from the same sentence until it appears uniquely once**, rather than keeping the same short token and re-guessing integer offsets.
3. **Preserve soundness without blocking valid quote expansion (`protected_signatures`)**: When `ATTEMPT_0` failed on `AMBIGUOUS_QUOTE`, allow `ATTEMPT_1` to satisfy a protected claim signature if its newly validated verbatim quote is a strict verbatim superset containing the earlier quote with the same or stricter target flags (`is_target_plan` / `is_target_result` never downgraded, zero claim erasure).

---

## Fix 2: Decouple Arithmetic Verification from Open-Ended English Prose Whitelisting (`~80%+` of Live `Unknown`)

**Observed failure**: `math_verifier.py` (`3,413` lines) lowered `Unknown` to `14.6%` on the 280-trajectory offline CPU rescore (40 `policy_test_pilot` families), then bounced back to **`56.86% (87/153)`** on 40 unseen `stage_b_train` families (`81/87` `student_unparseable_target_math`), even though `46/81` already had a verified `rhs == gold_int` equation, `32/81` had `\boxed{gold_int}`, and `31/81` were non-`ATTEMPT` (`CONTINUE`/`REQUEST_HELP`) turns.

**General, split-invariant fix (`math_verifier.py` + `provenance_ledger.py`)**:
1. **Split hazard screening from prose-prefix whitelisting**:
   - Keep **strict fail-closed hazard vetoes** on the clause/sentence surrounding an equation: explicit negation/repudiation (`not`, `wrong`, `incorrect`, `retract`), hypothetical/conditional modals (`if`, `suppose`, `assuming`, `would`, `maybe`, `unless`), external attribution (`you wrote`, `tutor said`, quoted text), and unbound algebraic variables (`x`, `let a = ...`).
   - Instead of requiring every benign English lead-in verb (`"they ate ..."`, `"she needs ..."`, `"her dog eats ..."`, `"One-fourth of 12 is ..."`, `"each chocolate cake requires ..., I will multiply ...: ..."`) to match a finite per-problem whitelist, extract the clean numeric equation core (`lhs = rhs`) whenever the surrounding clause passes the hazard checks and contains no conflicting extra numeric assertion.
   - Handle descriptive word-label LHS chains (`"Lisa's new marbles = 15 + 12 = 27"`, `"The difference = 27 - 8 = 19"`) uniformly by ignoring pure non-numeric descriptive LHS labels (without variables/operators) when followed by a verified numeric `expr = val` chain.
2. **Keep Layer-D consistent on non-final turns & verified final submissions (`provenance_ledger.py` + `event_resolver.py`)**:
   - On non-`ATTEMPT` turns (`CONTINUE` / `REQUEST_HELP`), quarantine unparseable intermediate prose-wrapped equations rather than letting `provenance_ledger.py:804` immediately absorb the whole trajectory as `Unknown_label` when no final submission is being made (while still blocking `C` promotion if any unresolved ambiguity touches the target derivation).
   - Keep every existing adversarial negative test (`test_core_invariants.py`) intact so ungrounded guesses, contradictions, repudiations, and spoiler leaks remain 100% blocked.

---

## Fix 3: Eliminate `Qwen3.8-27B` Untagged Meta-Monologue & Tutor Formatting Leaks (`tutor/draft` `4.67%` `length` + `18` `prior_tutor_math_unknown`)

**Observed failure**: `tutor/draft` hit `23/492 (4.67%)` `length` stops at `512` tokens, with **`9/23 (39.1%)`** slipping into untagged third-person scratchpad narration (`"Total for 10 days = 1000 lbs. The student's logic holds up. However, the instruction asks me..."`) even with `enable_thinking=false`; and `Qwen3.8-27B` tutor triggered `18` `prior_tutor_math_unknown` hits via LaTeX `\text{...}`, backtick-quoted equations, Unicode arrows `→`, and algebra `$x = ...$`.

**Fix (`schemas.py` `TUTOR_SYSTEM_PROMPT` + `math_verifier.py`)**:
1. Add concise direct-speech constraints to `TUTOR_SYSTEM_PROMPT` (applied symmetrically across all arms including `B0`–`V2_core` and `Free-K`):
   - Output ONLY the direct message to the student (2–4 concise sentences); never narrate instructions, evaluate the student in third person, or show scratchpad math.
   - Avoid LaTeX `\text{}`, backtick code blocks around equations, algebra variables, or arrow chains (`→`) in prose.
2. Ensure non-numeric Unicode arrow lists (`October → November → December`) are not misclassified as mathematical equations by `_RELATION`.

---

## Proposed Verification Gate Before Full Wave 4

After landing Fixes 1–3, run a single **15–20 min Stage 1 (Waves 0–2)** live 3×910B3 gate on `stage_b_train[:40]` (plus an out-of-split check on `design_val` 20 families so we test generalization across two distinct unseen splits!) requiring:
- Wave 0 `PASS` (including `qualify_stress` on live `Llama-3.1-8B-Instruct` & `Qwen3.8-27B`);
- Wave 2 `Unknown <= 15%` and `X <= 5%` (`retry_success > 50%`, `tutor/draft` meta-monologue `= 0`);
- Then immediately launch full Wave 4 Pilot (`1,000` trajectories, 140 sealed splits untouched).
